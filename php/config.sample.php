<?php
// PLUS-P: configuration. Copy this file to config.php (same folder) and set at least create_key.
return [
  // Key needed to create a new game (the "Spiel anlegen" form asks for it). Choose a long random text.
  // Empty = nobody can create games.
  'create_key' => '',

  // Where the games are stored. The default is the folder data/ next to this file (protected by its .htaccess).
  // 'data_dir' => __DIR__ . '/data',
];
