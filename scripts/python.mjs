// Commandes npm communes, exécutées par l'environnement Python du projet.
import { existsSync } from 'node:fs';
import { spawnSync } from 'node:child_process';
import { join } from 'node:path';

const venv = join('.venv', process.platform === 'win32' ? 'Scripts/python.exe' : 'bin/python');
const python = process.env.PYTHON || (existsSync(venv) ? venv : 'python3');
const command = process.argv[2];
const tasks = {
  build: [
    ['-m', 'compileall', '-q', 'app.py', 'config.py', 'database.py', 'security.py', 'generate_secrets.py', 'scripts'],
    ['-m', 'pytest', '-q', '--tb=short'],
  ],
  start: [['-m', 'streamlit', 'run', 'app.py', '--server.headless=true', ...process.argv.slice(3)]],
  test: [['-m', 'pytest', '-q', '--tb=short', ...process.argv.slice(3)]],
  setup: [['scripts/setup_local.py']],
  'test:neon': [['scripts/verify_neon.py', ...process.argv.slice(3)]],
};
if (!tasks[command]) throw new Error(`Commande inconnue : ${command}`);
for (const args of tasks[command]) {
  const result = spawnSync(python, args, { stdio: 'inherit', env: process.env });
  if (result.error) {
    console.error('Installer Python et les dépendances : voir README.md.', result.error.message);
    process.exit(1);
  }
  if (result.status !== 0) process.exit(result.status ?? 1);
}
