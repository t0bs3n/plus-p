<?php
// PLUS-P on PHP webspace: functions of api.php (PHP 8, no extensions beyond the defaults).
// PHP is only an authenticated store. All game logic (validation of submissions, period computation, team
// views) runs in TypeScript in the browsers; see PHP.md.
declare(strict_types=1);

const PLUSP_PHP_VERSION = 2;          // 2: mail
const PLUSP_ALPHABET = 'ABCDEFGHJKMNPQRSTUVWXYZ23456789';      // no 0/O, 1/I/L
const PLUSP_COMPANY_REC = 3263;
const PLUSP_PERSON_REC = 95;
const PLUSP_MAX_PERSON_RECORDS = 3000;
const PLUSP_COMPUTING_TTL = 120;                                 // seconds a 'begin' (or the last upload) keeps submissions closed
const PLUSP_BRAKE_LIMIT = 30;                                    // wrong keys per address ...
const PLUSP_BRAKE_WINDOW = 600;                                  // ... within 10 minutes

final class ApiError extends Exception {
  public int $status; public string $codeName;
  public function __construct(int $status, string $code, string $message = '') {
    parent::__construct($message !== '' ? $message : $code); $this->status = $status; $this->codeName = $code;
  }
}

// ------------------------------------------------------------------ configuration
function cfg(): array {
  static $c = null;
  if ($c !== null) return $c;
  $file = __DIR__ . '/config.php';
  $user = is_file($file) ? (require $file) : [];
  if (!is_array($user)) $user = [];
  $c = $user + [
    'create_key' => '', 'data_dir' => __DIR__ . '/data',
    'max_body' => 8 * 1024 * 1024, 'max_upload' => 16 * 1024 * 1024,
  ];
  $c['configured'] = is_file($file);
  return $c;
}

function data_dir(): string {
  $d = rtrim((string)cfg()['data_dir'], '/');
  if (!is_dir($d) && !@mkdir($d, 0700, true) && !is_dir($d)) throw new ApiError(500, 'storage', 'data directory cannot be created');
  // protection in case the data folder was not uploaded with its .htaccess
  if (!is_file("$d/.htaccess")) @file_put_contents("$d/.htaccess", "Require all denied\n<IfModule !mod_authz_core.c>\nDeny from all\n</IfModule>\n");
  if (!is_file("$d/index.html")) @file_put_contents("$d/index.html", '');
  return $d;
}

/** a random secret kept in the data directory: game directories are named by an HMAC of the id with it,
 *  so the files cannot be guessed even if the web server ignored the .htaccess protection */
function secret(): string {
  static $s = null;
  if ($s !== null) return $s;
  $f = data_dir() . '/.secret';
  if (!is_file($f)) {
    $fh = @fopen($f, 'x');
    if ($fh) { fwrite($fh, bin2hex(random_bytes(32))); fclose($fh); }
  }
  $s = trim((string)@file_get_contents($f));
  if (strlen($s) < 32) throw new ApiError(500, 'storage', 'secret missing');
  return $s;
}

function valid_id(string $id): bool { return (bool)preg_match('/^[A-Z0-9]{4,16}$/', $id); }
function game_dir(string $id): string { return data_dir() . '/g_' . substr(hash_hmac('sha256', $id, secret()), 0, 24); }

// ------------------------------------------------------------------ files
function atomic_write(string $file, string $data): void {
  $tmp = $file . '.' . bin2hex(random_bytes(6)) . '.tmp';
  if (@file_put_contents($tmp, $data) !== strlen($data)) { @unlink($tmp); throw new ApiError(500, 'storage', 'write failed'); }
  if (!@rename($tmp, $file)) { @unlink($tmp); throw new ApiError(500, 'storage', 'rename failed'); }
}
function read_json(string $file): ?array {
  $s = @file_get_contents($file);
  if ($s === false) return null;
  $j = json_decode($s, true);
  return is_array($j) ? $j : null;
}
function write_json(string $file, array $data): void {
  atomic_write($file, json_encode($data, JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE | JSON_PRESERVE_ZERO_FRACTION));
}

/** run $fn while holding the game's exclusive lock (flock on <game>/lock) */
function with_lock(string $dir, callable $fn) {
  $fh = @fopen("$dir/lock", 'c');
  if (!$fh) throw new ApiError(500, 'storage', 'lock file');
  try {
    if (!flock($fh, LOCK_EX)) throw new ApiError(500, 'storage', 'lock');
    return $fn();
  } finally { flock($fh, LOCK_UN); fclose($fh); }
}

function read_meta(string $id): ?array {
  if (!valid_id($id)) return null;
  return read_json(game_dir($id) . '/meta.json');
}
function write_meta(array $m): void { write_json(game_dir($m['id']) . '/meta.json', $m); }

function append_log(string $id, array $entry): void {
  @file_put_contents(game_dir($id) . '/log.jsonl', json_encode($entry, JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE) . "\n", FILE_APPEND | LOCK_EX);
}
// ------------------------------------------------------------------ mail (SPIELER.md 3.8)
// mail.jsonl in the game folder, one message per line: n (number), t, period, from (0 = game master), to (list), text.
// A team sees what it sent and what was sent to it; the game master sees every message (the original's copy rule).
const MAIL_MAX_TEXT = 1000;
const MAIL_MAX_TOTAL = 3000;
const MAIL_RATE = 20;                        // messages per sender within 10 minutes
function mail_all(string $id): array {
  $s = @file_get_contents(game_dir($id) . '/mail.jsonl');
  if ($s === false) return [];
  $out = [];
  foreach (explode("\n", $s) as $l) { if ($l === '') continue; $j = json_decode($l, true); if (is_array($j)) $out[] = $j; }
  return $out;
}
function mail_visible(array $all, array $who): array {
  if ($who['role'] === 'master') return $all;
  $u = $who['u'];
  return array_values(array_filter($all, fn($x) => $x['from'] === $u || in_array($u, $x['to'], true)));
}
function mail_summary(string $id, array $who): array {
  $v = mail_visible(mail_all($id), $who);
  $last = $v ? end($v)['n'] : 0;
  $lastIn = 0; $me = $who['role'] === 'master' ? 0 : $who['u'];
  foreach ($v as $x) if ($x['from'] !== $me) $lastIn = $x['n'];
  return ['count' => count($v), 'last' => $last, 'lastIn' => $lastIn];
}
function mail_send(string $id, array $m, array $who, array $b): array {
  $from = $who['role'] === 'master' ? 0 : $who['u'];
  $text = (string)($b['text'] ?? '');
  $text = preg_replace('/\r\n?/', "\n", $text);
  $text = trim(preg_replace('/[\x00-\x09\x0b-\x1f\x7f]/u', '', $text) ?? '');
  if ($text === '') throw new ApiError(400, 'bad_input', 'empty message');
  if (mb_strlen($text, 'UTF-8') > MAIL_MAX_TEXT) throw new ApiError(400, 'bad_input', 'message longer than ' . MAIL_MAX_TEXT . ' characters');
  $to = $b['to'] ?? null;
  if (!is_array($to) || !$to) throw new ApiError(400, 'bad_input', 'no recipient');
  $clean = [];
  foreach ($to as $r) { if (!int_in($r, 0, (int)$m['companies'])) throw new ApiError(400, 'bad_input', 'recipient'); $r = (int)$r; if ($r !== $from && !in_array($r, $clean, true)) $clean[] = $r; }
  if (!$clean) throw new ApiError(400, 'bad_input', 'no recipient');
  sort($clean);
  return with_lock(game_dir($id), function () use ($id, $m, $from, $clean, $text) {
    $all = mail_all($id);
    if (count($all) >= MAIL_MAX_TOTAL) throw new ApiError(429, 'mail_full', 'the mailbox of this game is full');
    $recent = 0; $since = time() - 600;
    foreach ($all as $x) if ($x['from'] === $from && strtotime($x['t']) >= $since) $recent++;
    if ($recent >= MAIL_RATE) throw new ApiError(429, 'too_many', 'too many messages, try again in a few minutes');
    $msg = ['n' => ($all ? end($all)['n'] : 0) + 1, 't' => now_iso(), 'period' => (int)$m['period'], 'from' => $from, 'to' => $clean, 'text' => $text];
    if (@file_put_contents(game_dir($id) . '/mail.jsonl', json_encode($msg, JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE) . "\n", FILE_APPEND) === false)
      throw new ApiError(500, 'storage', 'write failed');
    return ['ok' => true, 'message' => $msg];
  });
}
function read_log(string $id, int $limit): array {
  $s = @file_get_contents(game_dir($id) . '/log.jsonl');
  if ($s === false) return [];
  $lines = array_values(array_filter(explode("\n", $s), 'strlen'));
  $out = [];
  foreach (array_slice($lines, -max(1, min($limit, 5000))) as $l) { $j = json_decode($l, true); if (is_array($j)) $out[] = $j; }
  return $out;
}

// ------------------------------------------------------------------ time
function now_ms(): float { return floor(microtime(true) * 1000); }
function iso(float $ms): string {
  $d = DateTimeImmutable::createFromFormat('U.u', sprintf('%.3F', $ms / 1000), new DateTimeZone('UTC'));
  return $d->setTimezone(new DateTimeZone('UTC'))->format('Y-m-d\TH:i:s.v\Z');
}
function now_iso(): string { return iso(now_ms()); }
/** ISO timestamp -> ms, or null */
function parse_time($s): ?float {
  if (!is_string($s) || !preg_match('/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:\d{2}(\.\d{1,6})?)?(Z|[+-]\d{2}:?\d{2})$/', $s)) return null;
  try { $d = new DateTimeImmutable($s, new DateTimeZone('UTC')); } catch (Throwable $e) { return null; }
  return (float)$d->getTimestamp() * 1000 + (int)$d->format('v');
}
function norm_time($s): ?string { $t = parse_time($s); return $t === null ? null : iso($t); }

// ------------------------------------------------------------------ keys
function code(int $n): string { $s = ''; for ($i = 0; $i < $n; $i++) $s .= PLUSP_ALPHABET[random_int(0, strlen(PLUSP_ALPHABET) - 1)]; return $s; }
function grouped_key(int $groups): string { $g = []; for ($i = 0; $i < $groups; $i++) $g[] = code(4); return implode('-', $g); }
function norm_key($k): string { return preg_replace('/[\s\-_.]/', '', strtoupper((string)$k)); }
function key_hash(string $salt, string $key): string { return hash('sha256', $salt . ':plusp:' . norm_key($key)); }
/** the join key of company u, derived from the game master key (the dashboard derives the same in the browser) */
function join_key(string $masterKey, string $id, int $u): string {
  $h = hash_hmac('sha256', "join:$id:$u", norm_key($masterKey), true);
  $s = '';
  for ($i = 0; $i < 8; $i++) $s .= PLUSP_ALPHABET[ord($h[$i]) % strlen(PLUSP_ALPHABET)];
  return substr($s, 0, 4) . '-' . substr($s, 4);
}

// ------------------------------------------------------------------ brute-force brake
function client_ip(): string { return (string)($_SERVER['REMOTE_ADDR'] ?? '?'); }
function brake_file(string $ip): string {
  $d = data_dir() . '/_brake';
  if (!is_dir($d)) @mkdir($d, 0700);
  return $d . '/' . substr(hash('sha256', secret() . $ip), 0, 32);
}
function brake_blocked(string $ip): bool {
  $j = read_json(brake_file($ip));
  return $j && time() - (int)$j['since'] < PLUSP_BRAKE_WINDOW && (int)$j['n'] >= PLUSP_BRAKE_LIMIT;
}
function brake_fail(string $ip): void {
  $f = brake_file($ip);
  $j = read_json($f);
  if (!$j || time() - (int)$j['since'] >= PLUSP_BRAKE_WINDOW) $j = ['n' => 0, 'since' => time()];
  $j['n']++;
  @file_put_contents($f, json_encode($j), LOCK_EX);
  if (random_int(0, 50) === 0) foreach (glob(dirname($f) . '/*') ?: [] as $g) if (time() - (int)@filemtime($g) > 2 * PLUSP_BRAKE_WINDOW) @unlink($g);
}

// ------------------------------------------------------------------ game rules the store enforces
function computing_now(array $m): bool {
  return !empty($m['computing']) && time() - (int)$m['computing']['since'] < PLUSP_COMPUTING_TTL;
}
/** [open, reason]; PHP checks the time against the deadline on every request (mode Automatisch closes here) */
function submissions_open(array $m): array {
  if ((int)$m['period'] < 1) return [false, 'not_ready'];
  if (computing_now($m)) return [false, 'computing'];
  if (!empty($m['locked'])) return [false, 'locked'];
  $dl = parse_time($m['deadline'] ?? null);
  if ($dl !== null && $dl <= now_ms() && ($m['mode'] === 'automatic' || !empty($m['lockAtDeadline']))) return [false, 'deadline'];
  return [true, null];
}

/** VFS paths company u may write in period n (same list as server/paths.ts; matched case-insensitively) */
function writable_paths(int $u, int $n): array {
  $out = ["ARBDAT/u_{$u}_temp.dat", "ARBDAT/PERSDAT/MU{$u}_P{$n}.DAT", "ARBDAT/PERSDAT/BEN_U{$u}.DAT", "ARBDAT/PERSDAT/BES_U{$u}.DAT", "ARBDAT/PERSDAT/ABF{$u}.DAT", "ARBDAT/PERSDAT/KU{$u}.DAT"];
  for ($k = 1; $k <= 4; $k++) array_push($out, "ARBDAT/PERSDAT/TMP/MU{$u}.T{$k}", "ARBDAT/PERSDAT/TMP/BESCH/BEN_U{$u}.T{$k}", "ARBDAT/PERSDAT/TMP/BESCH/BES_U{$u}.T{$k}", "ARBDAT/FIN/ums{$u}_{$k}.idt");
  $map = [];
  foreach ($out as $p) $map[strtolower($p)] = $p;
  return $map;
}

/** structural checks of one submitted file (the content is validated by the game master's browser) */
function check_file(string $path, string $d): void {
  $name = strtolower($path); $n = strlen($d);
  if (str_ends_with($name, '_temp.dat')) { if ($n !== 5 * PLUSP_COMPANY_REC) throw new ApiError(400, 'invalid', "$path: must be 5 records of " . PLUSP_COMPANY_REC . ' bytes'); return; }
  if (preg_match('#persdat/ku\d+\.dat$#', $name)) { if ($n % 6 !== 0 || $n > 6 * 4 * 3000) throw new ApiError(400, 'invalid', "$path: must be records of 6 bytes"); return; }
  if (str_ends_with($name, '.idt')) {
    if ($n !== 2) throw new ApiError(400, 'invalid', "$path: must be 2 bytes");
    if ((ord($d[0]) | (ord($d[1]) << 8)) > 5000) throw new ApiError(400, 'invalid', "$path: transfer counter out of range");
    return;
  }
  if (preg_match('/abf\d+\.dat$/', $name)) { if ($n !== 8) throw new ApiError(400, 'invalid', "$path: must be 8 bytes"); return; }
  if ($n % PLUSP_PERSON_REC !== 0) throw new ApiError(400, 'invalid', "$path: must be whole records of " . PLUSP_PERSON_REC . ' bytes');
  if ($n / PLUSP_PERSON_REC > PLUSP_MAX_PERSON_RECORDS) throw new ApiError(400, 'invalid', "$path: too many records");
}

/** company names: up to 20 characters of code page 437 (as server/ownership.ts setCompanyName) */
function clean_name($name): string {
  static $cp = null;
  if ($cp === null) {
    $hi = json_decode('"ÇüéâäàåçêëèïîìÄÅÉæÆôöòûùÿÖÜ¢£¥₧ƒáíóúñÑªº¿⌐¬½¼¡«»░▒▓│┤╡╢╖╕╣║╗╝╜╛┐└┴┬├─┼╞╟╚╔╩╦╠═╬╧╨╤╥╙╘╒╓╫╪┘┌█▄▌▐▀αßΓπΣσµτΦΘΩδ∞φε∩≡±≥≤⌠⌡÷≈°∙·√ⁿ²■ "');
    $cp = [];
    for ($i = 0x20; $i < 0x7f; $i++) $cp[chr($i)] = true;
    foreach (preg_split('//u', $hi, -1, PREG_SPLIT_NO_EMPTY) as $ch) $cp[$ch] = true;
  }
  if (!is_string($name) || !mb_check_encoding($name, 'UTF-8')) throw new ApiError(400, 'invalid', 'name must be text');
  $s = trim(preg_replace('/[\x{0000}-\x{001f}]/u', '', $name));
  $s = mb_substr($s, 0, 20, 'UTF-8');
  foreach (preg_split('//u', $s, -1, PREG_SPLIT_NO_EMPTY) as $ch) if (!isset($cp[$ch])) throw new ApiError(400, 'invalid', 'name contains characters the game cannot store');
  return $s;
}

/** schedules as server/schedule.ts validateSchedule (the deadlines themselves are computed in the browser) */
function validate_schedule($s): array {
  if (!is_array($s) || !isset($s['kind']) || $s['kind'] === 'none') return ['kind' => 'none'];
  if ($s['kind'] === 'weekly') {
    $days = is_array($s['days'] ?? null) ? array_map('intval', $s['days']) : [];
    if (!$days) throw new ApiError(400, 'bad_schedule', 'weekly.days: ISO weekdays 1..7');
    foreach ($days as $d) if ($d < 1 || $d > 7) throw new ApiError(400, 'bad_schedule', 'weekly.days: ISO weekdays 1..7');
    if (!is_string($s['time'] ?? null) || !preg_match('/^([01]\d|2[0-3]):[0-5]\d$/', $s['time'])) throw new ApiError(400, 'bad_schedule', 'weekly.time: HH:MM');
    $tz = is_string($s['tz'] ?? null) && $s['tz'] !== '' ? $s['tz'] : 'Europe/Berlin';
    try { new DateTimeZone($tz); } catch (Throwable $e) { throw new ApiError(400, 'bad_schedule', 'unknown time zone ' . $tz); }
    $days = array_values(array_unique($days)); sort($days);
    return ['kind' => 'weekly', 'days' => $days, 'time' => $s['time'], 'tz' => $tz];
  }
  if ($s['kind'] === 'list') {
    if (!is_array($s['deadlines'] ?? null) || count($s['deadlines']) > 500) throw new ApiError(400, 'bad_schedule', 'list.deadlines: array of timestamps');
    $ds = [];
    foreach ($s['deadlines'] as $x) { $t = norm_time($x); if ($t === null) throw new ApiError(400, 'bad_schedule', 'bad timestamp'); $ds[] = $t; }
    sort($ds);
    return ['kind' => 'list', 'deadlines' => $ds];
  }
  throw new ApiError(400, 'bad_schedule', 'schedule.kind: none, weekly or list');
}

