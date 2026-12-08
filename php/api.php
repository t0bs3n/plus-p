<?php
// PLUS-P on PHP webspace: the HTTP API (see PHP.md). Routes come as api.php?r=/games/ID/state or, with
// mod_rewrite, as /api/games/ID/state. PHP stores games and checks keys, periods and deadlines; the period
// computation, the validation of submissions and the team views are made in the game master's browser.
declare(strict_types=1);
ini_set('display_errors', '0');
require __DIR__ . '/lib.php';

// ------------------------------------------------------------------ request and response helpers
function out_json(int $status, $data): never {
  http_response_code($status);
  header('Content-Type: application/json; charset=utf-8');
  header('Cache-Control: no-store');
  header('X-Content-Type-Options: nosniff');
  echo json_encode($data, JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE | JSON_PRESERVE_ZERO_FRACTION);
  exit;
}
function out_file(string $file, array $headers): never {
  $n = @filesize($file);
  if ($n === false) throw new ApiError(503, 'retry', 'state is being replaced, try again');
  http_response_code(200);
  header('Content-Type: application/octet-stream');
  header('Cache-Control: no-store');
  header('X-Content-Type-Options: nosniff');
  header('Content-Length: ' . $n);
  foreach ($headers as $k => $v) header("$k: $v");
  readfile($file);
  exit;
}
function raw_body(int $max): string {
  $len = (int)($_SERVER['CONTENT_LENGTH'] ?? 0);
  if ($len > $max) throw new ApiError(413, 'too_large', 'request body too large');
  $s = (string)file_get_contents('php://input', false, null, 0, $max + 1);
  if (strlen($s) > $max) throw new ApiError(413, 'too_large', 'request body too large');
  return $s;
}
function body(): array {
  $s = raw_body((int)cfg()['max_body']);
  if ($s === '') return [];
  $j = json_decode($s, true);
  if (!is_array($j)) throw new ApiError(400, 'bad_json', 'body is not JSON');
  return $j;
}
function key_of(): ?string {
  foreach (['HTTP_X_PLUSP_KEY', 'HTTP_AUTHORIZATION', 'REDIRECT_HTTP_AUTHORIZATION'] as $h) {
    $v = $_SERVER[$h] ?? null;
    if (!is_string($v) || $v === '') continue;
    if ($h !== 'HTTP_X_PLUSP_KEY') { if (!preg_match('/^Bearer\s+(.+)$/i', $v, $m)) continue; $v = $m[1]; }
    return trim($v);
  }
  return null;
}
function int_in($v, int $lo, int $hi): bool { return is_int($v) || (is_string($v) && preg_match('/^-?\d+$/', $v)) ? ((int)$v >= $lo && (int)$v <= $hi) : (is_float($v) && floor($v) === $v && $v >= $lo && $v <= $hi); }

// ------------------------------------------------------------------ games
function authenticate(array $m, ?string $key): array {
  if ($key === null || $key === '') throw new ApiError(401, 'no_key', 'key required');
  $h = key_hash($m['salt'], $key);
  if (hash_equals($m['masterKeyHash'], $h)) return ['role' => 'master'];
  foreach ($m['joinKeyHashes'] as $i => $jh) if (hash_equals($jh, $h)) return ['role' => 'team', 'u' => $i + 1];
  throw new ApiError(403, 'bad_key', 'wrong key');
}
function require_master(array $who): void { if ($who['role'] !== 'master') throw new ApiError(403, 'not_master', 'game master key required'); }
function require_ready(array $m): void { if ((int)$m['period'] < 1) throw new ApiError(409, 'not_ready', 'the game is still being set up'); }

function next_deadline(array $s, float $after): ?string {
  if ($s['kind'] === 'list') { foreach ($s['deadlines'] as $d) if (parse_time($d) > $after) return $d; return null; }
  if ($s['kind'] === 'weekly') {
    $tz = new DateTimeZone($s['tz']);
    $base = DateTimeImmutable::createFromFormat('U', (string)intdiv((int)$after, 1000))->setTimezone($tz);
    for ($i = 0; $i <= 8; $i++) {
      $day = $base->modify("+$i day");
      if (!in_array((int)$day->format('N'), $s['days'], true)) continue;
      $t = new DateTimeImmutable($day->format('Y-m-d') . ' ' . $s['time'], $tz);
      $ms = (float)$t->getTimestamp() * 1000;
      if ($ms > $after) return iso($ms);
    }
  }
  return null;
}

function status_of(array $m, array $who): array {
  [$open, $reason] = submissions_open($m);
  $base = [
    'id' => $m['id'], 'name' => $m['name'], 'mode' => $m['mode'], 'rules' => $m['rules'], 'companies' => $m['companies'],
    'period' => $m['period'], 'version' => $m['version'], 'locked' => $m['locked'], 'open' => $open, 'closedReason' => $reason,
    'computing' => computing_now($m), 'deadline' => $m['deadline'], 'schedule' => $m['schedule'], 'lockAtDeadline' => $m['lockAtDeadline'],
    'lastComputed' => $m['lastComputed'], 'serverTime' => now_iso(), 'names' => $m['names'], 'backend' => 'php', 'ready' => $m['period'] >= 1,
    'mail' => mail_summary($m['id'], $who),
  ];
  if ($who['role'] === 'team') return $base + ['role' => 'team', 'company' => $who['u'], 'team' => $m['teams'][(string)$who['u']]];
  $teams = [];
  for ($u = 1; $u <= $m['companies']; $u++)
    $teams[] = ['company' => $u, 'name' => $m['names'][$u - 1] ?? '', 'joinKey' => null] + $m['teams'][(string)$u] + ['specialPayment' => $m['payments'][$u - 1] ?? 0];
  return $base + ['role' => 'master', 'teams' => $teams, 'log' => read_log($m['id'], 40)];
}

function create_game(array $b): array {
  $n = $b['companies'] ?? 4; $size = $b['size'] ?? 1; $am = $b['labourMarket'] ?? 1; $cyc = $b['cycle'] ?? 1; $rules = $b['rules'] ?? 2026;
  if (!int_in($n, 2, 20)) throw new ApiError(400, 'bad_input', 'companies must be 2..20');
  foreach (['size' => $size, 'labourMarket' => $am, 'cycle' => $cyc] as $k => $v) if (!int_in($v, 0, 2)) throw new ApiError(400, 'bad_input', "$k must be 0, 1 or 2");
  if (!in_array((int)$rules, [1997, 2026], true) || !int_in($rules, 1997, 2026)) throw new ApiError(400, 'bad_input', 'rules must be 1997 or 2026');
  $mode = ($b['mode'] ?? '') === 'automatic' ? 'automatic' : 'moderated';
  $schedule = validate_schedule($b['schedule'] ?? null);
  $deadline = next_deadline($schedule, now_ms());
  if (!empty($b['deadline'])) { $deadline = norm_time($b['deadline']); if ($deadline === null) throw new ApiError(400, 'bad_input', 'deadline'); }
  if ($mode === 'automatic' && $deadline === null) throw new ApiError(400, 'bad_schedule', 'automatic mode needs a schedule with a future deadline');
  $name = mb_substr(trim((string)($b['name'] ?? '')), 0, 60, 'UTF-8');
  $n = (int)$n;
  for ($attempt = 0; ; $attempt++) {
    $id = code(6); $dir = game_dir($id);
    $masterKey = grouped_key(3);
    $joinKeys = [];
    for ($u = 1; $u <= $n; $u++) $joinKeys[] = join_key($masterKey, $id, $u);
    if (count(array_unique(array_map('norm_key', $joinKeys))) !== $n) continue;
    if (@mkdir($dir, 0700)) break;
    if ($attempt > 20) throw new ApiError(500, 'storage', 'cannot create game directory');
  }
  mkdir("$dir/periods", 0700);
  $salt = bin2hex(random_bytes(16));
  $teams = [];
  for ($u = 1; $u <= $n; $u++) $teams[(string)$u] = ['state' => 'none', 'lastChange' => null, 'saves' => 0, 'rev' => 0, 'rejected' => null];
  $token = bin2hex(random_bytes(16));
  $m = [
    'id' => $id, 'name' => $name !== '' ? $name : 'PLUS-P', 'created' => now_iso(), 'mode' => $mode, 'companies' => $n,
    'size' => (int)$size, 'labourMarket' => (int)$am, 'cycle' => (int)$cyc, 'rules' => (int)$rules,
    'salt' => $salt, 'masterKeyHash' => key_hash($salt, $masterKey), 'joinKeyHashes' => array_map(fn($k) => key_hash($salt, $k), $joinKeys),
    'period' => 0, 'version' => 1, 'locked' => false, 'schedule' => $schedule, 'deadline' => $deadline,
    'lockAtDeadline' => ($b['lockAtDeadline'] ?? true) !== false, 'teams' => $teams, 'lastComputed' => null,
    'names' => array_fill(0, $n, ''), 'payments' => array_fill(0, $n, 0),
    'computing' => ['token' => $token, 'since' => time()], 'files' => null, 'backend' => PLUSP_PHP_VERSION,
  ];
  write_meta($m);
  append_log($id, ['t' => now_iso(), 'type' => 'create', 'companies' => $n, 'size' => (int)$size, 'labourMarket' => (int)$am, 'cycle' => (int)$cyc, 'rules' => (int)$rules, 'mode' => $mode, 'deadline' => $deadline]);
  $jk = [];
  foreach ($joinKeys as $i => $k) $jk[] = ['company' => $i + 1, 'key' => $k];
  return ['id' => $id, 'masterKey' => $masterKey, 'joinKeys' => $jk, 'period' => 0, 'mode' => $mode, 'deadline' => $deadline, 'version' => 1, 'token' => $token];
}

function read_sub(array $m, int $u): ?array {
  $s = read_json(game_dir($m['id']) . "/sub_$u.json");
  return $s && ($s['period'] ?? null) === $m['period'] ? $s : null;
}
function sub_view(array $m, int $u): array {
  $t = $m['teams'][(string)$u];
  $s = read_sub($m, $u) ?? ['files' => (object)[]];
  return ['period' => $m['period'], 'company' => $u, 'rev' => $t['rev'], 'state' => $t['state'], 'files' => $s['files'] ?: (object)[],
    'chosen' => $s['chosen'] ?? null, 'live' => $s['live'] ?? null, 'savedAt' => $s['savedAt'] ?? null];
}

function submit(string $id, int $u, array $b): array {
  $dir = game_dir($id);
  return with_lock($dir, function () use ($id, $u, $b, $dir) {
    $m = read_meta($id);
    $period = $b['period'] ?? null;
    if (!is_int($period)) throw new ApiError(400, 'invalid', 'period missing');
    if ($period !== $m['period']) throw new ApiError(409, 'stale_period', "period $period is over, the game is in period {$m['period']}");
    [$open, $reason] = submissions_open($m);
    if (!$open) throw new ApiError(423, 'closed_' . $reason, "submissions are closed ($reason)");
    $t = &$m['teams'][(string)$u];
    if (array_key_exists('rev', $b) && $b['rev'] !== null && $b['rev'] !== $t['rev']) throw new ApiError(409, 'conflict', "state changed elsewhere (revision {$t['rev']}, yours " . json_encode($b['rev']) . ')');
    $allowed = writable_paths($u, (int)$m['period']);
    $files = $b['files'] ?? [];
    if (!is_array($files)) throw new ApiError(400, 'invalid', 'files must be an object');
    $decoded = [];
    foreach ($files as $p => $b64) {
      $target = $allowed[strtolower((string)$p)] ?? null;
      if ($target === null) throw new ApiError(403, 'forbidden', "not writable for company $u: " . mb_substr((string)$p, 0, 80));
      if (!is_string($b64)) throw new ApiError(400, 'invalid', "$p: content must be base64");
      $d = base64_decode($b64, true);
      if ($d === false) throw new ApiError(400, 'invalid', "$p: content must be base64");
      check_file($target, $d);
      $decoded[$target] = $b64;
    }
    foreach (['chosen', 'live'] as $k) if (array_key_exists($k, $b) && $b[$k] !== null && !(is_int($b[$k]) && $b[$k] >= 1 && $b[$k] <= 4)) throw new ApiError(400, 'invalid', "$k must be 1..4");
    // merge into the pending submission of this period
    $s = read_sub($m, $u) ?? ['period' => $m['period'], 'files' => []];
    foreach ($decoded as $p => $b64) $s['files'][$p] = $b64;
    if (isset($b['chosen'])) $s['chosen'] = $b['chosen'];
    if (isset($b['live'])) $s['live'] = $b['live'];
    $s['savedAt'] = now_iso();
    $enc = json_encode($s, JSON_UNESCAPED_SLASHES);
    if (strlen($enc) > 4 * (int)cfg()['max_body']) throw new ApiError(413, 'too_large', 'submission too large');
    $changed = count($decoded) > 0 || isset($b['chosen']) || isset($b['live']);
    $t['rev'] += count($decoded) ? 1 : 0;
    $t['saves'] += 1; $t['lastChange'] = $s['savedAt'];
    if (!empty($b['final'])) $t['state'] = 'submitted'; elseif ($changed && $t['state'] !== 'submitted') $t['state'] = 'draft';
    if (($b['final'] ?? null) === false) $t['state'] = 'draft';
    $s['rev'] = $t['rev']; $s['final'] = $t['state'] === 'submitted';
    atomic_write("$dir/sub_$u.json", json_encode($s, JSON_UNESCAPED_SLASHES));
    $m['version'] += 1;
    $res = ['ok' => true, 'period' => $m['period'], 'rev' => $t['rev'], 'state' => $t['state'], 'savedAt' => $t['lastChange'], 'files' => count($decoded)];
    unset($t);
    write_meta($m);
    append_log($id, ['t' => $s['savedAt'], 'type' => 'submit', 'company' => $u, 'period' => $m['period'], 'final' => !empty($b['final']), 'files' => array_keys($decoded), 'chosen' => $b['chosen'] ?? null]);
    return $res;
  });
}

/** change meta under the lock: $fn edits $m and returns [result, log entry or null] */
function update_meta(string $id, callable $fn): array {
  return with_lock(game_dir($id), function () use ($id, $fn) {
    $m = read_meta($id);
    [$res, $log] = $fn($m);
    $m['version'] += 1;
    write_meta($m);
    if ($log) append_log($id, ['t' => now_iso()] + $log);
    return $res;
  });
}

function stage_dir(string $id, string $token): string {
  if (!preg_match('/^[a-f0-9]{32}$/', $token)) throw new ApiError(400, 'bad_input', 'token');
  return game_dir($id) . "/stage-$token";
}
function rm_tree(string $d): void {
  foreach (glob("$d/*") ?: [] as $f) is_dir($f) ? rm_tree($f) : @unlink($f);
  @rmdir($d);
}

function begin(string $id): array {
  $dir = game_dir($id);
  foreach (glob("$dir/stage-*") ?: [] as $old) if (time() - (int)@filemtime($old) > 3600) rm_tree($old);
  return with_lock($dir, function () use ($id) {
    $m = read_meta($id);
    require_ready($m);
    if (computing_now($m)) throw new ApiError(409, 'busy', 'another computation of this period is running (started ' . (time() - (int)$m['computing']['since']) . ' s ago)');
    $token = bin2hex(random_bytes(16));
    $m['computing'] = ['token' => $token, 'since' => time()];
    $m['version'] += 1;
    write_meta($m);
    return ['ok' => true, 'token' => $token, 'period' => $m['period'], 'version' => $m['version']];
  });
}

function upload(string $id, array $m): array {
  $token = (string)($_GET['token'] ?? '');
  $d = stage_dir($id, $token);
  if (empty($m['computing']) || !hash_equals($m['computing']['token'], $token)) throw new ApiError(409, 'conflict', 'no computation with this token');
  $slot = (string)($_GET['slot'] ?? '');
  if ($slot === 'full') $name = 'full.blob';
  elseif ($slot === 'team' && int_in($_GET['company'] ?? null, 1, (int)$m['companies'])) $name = 'team-' . (int)$_GET['company'] . '.blob';
  else throw new ApiError(400, 'bad_input', 'slot');
  $data = raw_body((int)cfg()['max_upload']);
  if (strlen($data) < 8) throw new ApiError(400, 'bad_input', 'empty upload');
  $magic = substr($data, 0, 4);
  if ($magic !== 'PPG1' && substr($data, 0, 2) !== "\x1f\x8b") throw new ApiError(400, 'bad_input', 'not a PLUS-P game file');
  if (!is_dir($d) && !@mkdir($d, 0700) && !is_dir($d)) throw new ApiError(500, 'storage', 'stage');
  atomic_write("$d/$name", $data);
  // each upload keeps the computation alive (submissions stay closed while the game master's browser works)
  with_lock(game_dir($id), function () use ($id, $token) {
    $m = read_meta($id);
    if (!empty($m['computing']) && hash_equals($m['computing']['token'], $token)) { $m['computing']['since'] = time(); write_meta($m); }
  });
  return ['ok' => true, 'slot' => $slot, 'bytes' => strlen($data)];
}

function commit(string $id, array $b): array {
  $dir = game_dir($id);
  return with_lock($dir, function () use ($id, $b, $dir) {
    $m = read_meta($id);
    $token = (string)($b['token'] ?? '');
    $stage = stage_dir($id, $token);
    if (empty($m['computing']) || !hash_equals($m['computing']['token'], $token)) throw new ApiError(409, 'conflict', 'another computation was started or finished meanwhile');
    if (($b['expectPeriod'] ?? null) !== $m['period']) throw new ApiError(409, 'stale_period', "the game is in period {$m['period']}");
    if (($b['expectVersion'] ?? null) !== $m['version']) throw new ApiError(409, 'conflict', 'the game changed during the computation');
    $from = (int)$m['period'];
    $to = $b['period'] ?? null;
    if (!is_int($to) || $to < 1 || ($from >= 1 && $to !== $from + 1)) throw new ApiError(400, 'bad_input', 'period');
    foreach ($b['used'] ?? [] as $u => $rev) if (($m['teams'][(string)$u]['rev'] ?? null) !== $rev) throw new ApiError(409, 'conflict', "team $u saved during the computation");
    $n = (int)$m['companies'];
    if (!is_file("$stage/full.blob")) throw new ApiError(400, 'bad_input', 'full blob missing');
    for ($u = 1; $u <= $n; $u++) if (!is_file("$stage/team-$u.blob")) throw new ApiError(400, 'bad_input', "team blob $u missing");
    $names = $m['names'];
    if (isset($b['names'])) {
      if (!is_array($b['names']) || count($b['names']) !== $n) throw new ApiError(400, 'bad_input', 'names');
      $names = array_map('clean_name', array_values($b['names']));
    }
    $deadline = $m['deadline'];
    if (array_key_exists('deadline', $b)) { $deadline = $b['deadline'] === null ? null : norm_time($b['deadline']); if ($b['deadline'] !== null && $deadline === null) throw new ApiError(400, 'bad_input', 'deadline'); }
    // install the new state: blobs under new names, the start snapshot, then meta.json (the commit point)
    $v = $m['version'] + 1;
    $old = $m['files'];
    $files = ['full' => "full-$v.blob", 'teams' => []];
    if (!@copy("$stage/full.blob", sprintf('%s/periods/p%03d.blob', $dir, $to))) throw new ApiError(500, 'storage', 'snapshot');
    if (!@rename("$stage/full.blob", "$dir/{$files['full']}")) throw new ApiError(500, 'storage', 'install');
    for ($u = 1; $u <= $n; $u++) { $files['teams'][(string)$u] = "team-$u-$v.blob"; if (!@rename("$stage/team-$u.blob", "$dir/team-$u-$v.blob")) throw new ApiError(500, 'storage', 'install'); }
    $rejected = [];
    foreach ($b['rejected'] ?? [] as $r) if (is_array($r) && int_in($r['company'] ?? null, 1, $n))
      $rejected[(int)$r['company']] = ['period' => $from, 'reason' => mb_substr((string)($r['reason'] ?? ''), 0, 300, 'UTF-8')];
    $submitted = [];
    foreach ($m['teams'] as $u => &$t) {
      $submitted[] = ['company' => (int)$u, 'state' => $t['state']];
      $t['state'] = 'none'; $t['saves'] = 0; $t['rev'] += 1; $t['lastChange'] = null;
      $t['rejected'] = $rejected[(int)$u] ?? ($from >= 1 ? null : $t['rejected']);
    }
    unset($t);
    $passed = $m['deadline'];
    $m['files'] = $files; $m['period'] = $to; $m['version'] = $v; $m['names'] = $names; $m['deadline'] = $deadline;
    $m['payments'] = array_fill(0, $n, 0); $m['locked'] = false; $m['computing'] = null;
    $m['lastComputed'] = now_iso();
    write_meta($m);
    // clean up: pending submissions of the old period, the stage, blobs older than the previous version
    for ($u = 1; $u <= $n; $u++) @unlink("$dir/sub_$u.json");
    rm_tree($stage);
    $keep = array_merge([$files['full']], array_values($files['teams']), $old ? array_merge([$old['full']], array_values($old['teams'])) : []);
    foreach (glob("$dir/*.blob") ?: [] as $f) if (!in_array(basename($f), $keep, true)) @unlink($f);
    if ($from >= 1) append_log($id, ['t' => $m['lastComputed'], 'type' => 'compute', 'by' => ($b['by'] ?? '') === 'auto' ? 'auto' : 'master', 'from' => $from, 'to' => $to,
      'ms' => (int)($b['ms'] ?? 0), 'deadline' => $passed, 'next' => $deadline, 'submitted' => $submitted, 'rejected' => array_values(array_map(fn($u, $r) => ['company' => $u] + $r, array_keys($rejected), $rejected))]);
    else append_log($id, ['t' => $m['lastComputed'], 'type' => 'ready', 'period' => $to]);
    return ['ok' => true, 'period' => $to, 'version' => $v, 'next' => $deadline];
  });
}

// ------------------------------------------------------------------ routing
try {
  $route = (string)($_GET['r'] ?? ($_SERVER['PATH_INFO'] ?? ''));
  $route = '/' . ltrim(preg_replace('#^/?api/#', '/', $route), '/');
  $method = $_SERVER['REQUEST_METHOD'] ?? 'GET';
  $ip = client_ip();
  if ($route === '/health' || $route === '/') out_json(200, ['ok' => true, 'time' => now_iso(), 'backend' => 'php', 'version' => PLUSP_PHP_VERSION, 'configured' => cfg()['configured'] && cfg()['create_key'] !== '']);
  if ($route === '/games' && $method === 'POST') {
    if (brake_blocked($ip)) throw new ApiError(429, 'too_many', 'too many failed attempts, try again later');
    $ck = (string)cfg()['create_key'];
    if ($ck === '') throw new ApiError(403, 'not_configured', 'creating games is switched off: set create_key in config.php');
    $k = key_of();
    if ($k === null || !hash_equals($ck, $k)) { brake_fail($ip); throw new ApiError(403, 'bad_key', 'creating games needs the creation key from config.php'); }
    out_json(201, create_game(body()));
  }
  if (!preg_match('#^/games/([A-Za-z0-9]{4,16})(?:/([a-z]+))?/?$#', $route, $mm)) throw new ApiError(404, 'not_found', 'no such endpoint');
  $id = strtoupper($mm[1]); $action = $mm[2] ?? '';
  if (brake_blocked($ip)) throw new ApiError(429, 'too_many', 'too many failed attempts, try again later');
  try {
    $m = read_meta($id);
    if (!$m) throw new ApiError(404, 'no_game', 'no such game');
    $who = authenticate($m, key_of());
  } catch (ApiError $e) { if ($e->status === 403 || $e->status === 404) brake_fail($ip); throw $e; }
  $get = $method === 'GET'; $post = $method === 'POST';
  $master = $who['role'] === 'master';

  if ($action === '' && $get) out_json(200, status_of($m, $who));
  if ($action === 'state' && $get) {
    require_ready($m);
    $q = $_GET['company'] ?? null;
    if (!$master) { if ($q !== null && (int)$q !== $who['u']) throw new ApiError(403, 'forbidden', 'own company only'); $u = $who['u']; }
    else { if ($q !== null && !int_in($q, 0, (int)$m['companies'])) throw new ApiError(400, 'bad_input', 'company'); $u = (int)($q ?? 0); }
    $file = game_dir($id) . '/' . ($u === 0 ? $m['files']['full'] : $m['files']['teams'][(string)$u]);
    out_file($file, ['X-PlusP-Period' => $m['period'], 'X-PlusP-Company' => $u, 'X-PlusP-Version' => $m['version'], 'X-PlusP-Rev' => $u ? $m['teams'][(string)$u]['rev'] : 0]);
  }
  if ($action === 'submission' && $get) {
    $q = $_GET['company'] ?? null;
    if (!$master) { if ($q !== null && (int)$q !== $who['u']) throw new ApiError(403, 'forbidden', 'own company only'); $u = $who['u']; }
    else { if (!int_in($q, 1, (int)$m['companies'])) throw new ApiError(400, 'bad_input', 'company'); $u = (int)$q; }
    out_json(200, sub_view($m, $u));
  }
  if ($action === 'submit' && $post) {
    if ($master) throw new ApiError(403, 'not_team', 'submissions come from a team key');
    out_json(200, submit($id, $who['u'], body()));
  }
  if ($action === 'name' && $post) {
    $b = body();
    if (!$master && isset($b['company']) && (int)$b['company'] !== $who['u']) throw new ApiError(403, 'forbidden', 'own company only');
    $u = $master ? ($b['company'] ?? null) : $who['u'];
    if (!int_in($u, 1, (int)$m['companies'])) throw new ApiError(400, 'bad_input', 'company');
    $u = (int)$u; $clean = clean_name($b['name'] ?? '');
    out_json(200, update_meta($id, function (&$m) use ($u, $clean, $who) {
      $m['names'][$u - 1] = $clean;
      return [['ok' => true, 'name' => $clean], ['type' => 'name', 'company' => $u, 'name' => $clean, 'by' => $who['role']]];
    }));
  }
  if ($action === 'mail' && $get) out_json(200, ['messages' => mail_visible(mail_all($id), $who)]);
  if ($action === 'mail' && $post) out_json(200, mail_send($id, $m, $who, body()));
  if ($action === 'compute') throw new ApiError(501, 'client_compute', 'on PHP hosting the period is computed in the game master\'s browser (begin, upload, commit)');

  // ---- game master
  require_master($who);
  if ($action === 'submissions' && $get) {
    require_ready($m);
    $subs = []; $revs = [];
    for ($u = 1; $u <= $m['companies']; $u++) { $subs[(string)$u] = read_sub($m, $u); $revs[(string)$u] = $m['teams'][(string)$u]['rev']; }
    out_json(200, ['period' => $m['period'], 'version' => $m['version'], 'subs' => $subs, 'revs' => $revs, 'names' => $m['names'], 'payments' => $m['payments']]);
  }
  if ($action === 'begin' && $post) out_json(200, begin($id));
  if ($action === 'upload' && $post) out_json(200, upload($id, $m));
  if ($action === 'commit' && $post) out_json(200, commit($id, body()));
  if ($action === 'abort' && $post) {
    $b = body();
    out_json(200, with_lock(game_dir($id), function () use ($id, $b) {
      $m = read_meta($id);
      if (empty($m['computing']) || !hash_equals($m['computing']['token'], (string)($b['token'] ?? ''))) return ['ok' => true, 'aborted' => false];
      $m['computing'] = null;                    // no version change: nothing of the game changed
      write_meta($m);
      append_log($id, ['t' => now_iso(), 'type' => 'abort', 'message' => mb_substr((string)($b['reason'] ?? ''), 0, 300, 'UTF-8')]);
      return ['ok' => true, 'aborted' => true];
    }));
  }
  if ($action === 'lock' && $post) {
    $b = body();
    out_json(200, update_meta($id, function (&$m) use ($b) {
      $m['locked'] = ($b['locked'] ?? true) !== false;
      return [['ok' => true, 'locked' => $m['locked']], ['type' => $m['locked'] ? 'lock' : 'unlock', 'period' => $m['period']]];
    }));
  }
  if ($action === 'schedule' && $post) {
    $b = body();
    out_json(200, update_meta($id, function (&$m) use ($b) {
      if (array_key_exists('schedule', $b)) { $m['schedule'] = validate_schedule($b['schedule']); $m['deadline'] = next_deadline($m['schedule'], now_ms()); }
      if (array_key_exists('deadline', $b)) {
        if ($b['deadline'] === null || $b['deadline'] === '') $m['deadline'] = null;
        else { $d = norm_time($b['deadline']); if ($d === null) throw new ApiError(400, 'bad_input', 'deadline'); $m['deadline'] = $d; }
      }
      if (array_key_exists('lockAtDeadline', $b)) $m['lockAtDeadline'] = (bool)$b['lockAtDeadline'];
      if (in_array($b['mode'] ?? null, ['automatic', 'moderated'], true)) $m['mode'] = $b['mode'];
      if ($m['mode'] === 'automatic' && !$m['deadline']) throw new ApiError(400, 'bad_schedule', 'automatic mode needs a deadline');
      return [['ok' => true, 'deadline' => $m['deadline'], 'schedule' => $m['schedule'], 'mode' => $m['mode']], ['type' => 'schedule', 'schedule' => $m['schedule'], 'deadline' => $m['deadline'], 'mode' => $m['mode']]];
    }));
  }
  if ($action === 'payment' && $post) {
    $b = body();
    $u = $b['company'] ?? null; $a = $b['amount'] ?? null;
    if (!int_in($u, 1, (int)$m['companies'])) throw new ApiError(400, 'bad_input', 'company');
    if (!(is_int($a) || is_float($a)) || !is_finite((float)$a) || $a < 0 || $a > 10000000) throw new ApiError(400, 'invalid', 'special payment must be 0..10000000');
    out_json(200, update_meta($id, function (&$m) use ($u, $a) {
      $m['payments'][(int)$u - 1] = $a;
      return [['ok' => true], ['type' => 'payment', 'company' => (int)$u, 'amount' => $a, 'period' => $m['period']]];
    }));
  }
  if ($action === 'backup' && $get) {
    require_ready($m);
    out_file(game_dir($id) . '/' . $m['files']['full'], ['Content-Disposition' => "attachment; filename=\"plusp-$id-p{$m['period']}.ppg\"", 'X-PlusP-Period' => $m['period']]);
  }
  if ($action === 'log' && $get) out_json(200, read_log($id, (int)($_GET['limit'] ?? 500)));
  throw new ApiError(404, 'not_found', 'no such endpoint');
} catch (ApiError $e) {
  out_json($e->status, ['error' => $e->codeName, 'message' => $e->getMessage()]);
} catch (Throwable $e) {
  error_log('PLUS-P: ' . $e);
  out_json(500, ['error' => 'internal', 'message' => 'internal error']);
}
