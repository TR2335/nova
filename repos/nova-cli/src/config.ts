import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { homedir } from 'node:os';
import { dirname, join } from 'node:path';

export interface NovaConfig {
  server?: string;
  token?: string;
  output?: 'json' | 'table' | 'compact';
}

const CONFIG_DIR = join(homedir(), '.nova');
const CONFIG_PATH = join(CONFIG_DIR, 'config.json');

export function loadConfig(): NovaConfig {
  if (!existsSync(CONFIG_PATH)) return {};
  try {
    return JSON.parse(readFileSync(CONFIG_PATH, 'utf-8'));
  } catch {
    return {};
  }
}

export function saveConfig(config: NovaConfig): void {
  mkdirSync(dirname(CONFIG_PATH), { recursive: true });
  writeFileSync(CONFIG_PATH, JSON.stringify(config, null, 2) + '\n');
}

export function updateConfig(patch: Partial<NovaConfig>): void {
  const config = loadConfig();
  Object.assign(config, patch);
  // Remove undefined/null values
  for (const key of Object.keys(config) as (keyof NovaConfig)[]) {
    if (config[key] == null) delete config[key];
  }
  saveConfig(config);
}

/** Resolve a setting with priority: CLI flag > env var > config file */
export function resolveServer(flag?: string): string | undefined {
  return flag || process.env.NOVA_SERVER || loadConfig().server;
}

export function resolveToken(flag?: string): string | undefined {
  return flag || process.env.NOVA_TOKEN || loadConfig().token;
}

export function resolveOutput(flag?: string): 'json' | 'table' | 'compact' {
  const v = flag || process.env.NOVA_OUTPUT || loadConfig().output;
  if (v === 'table' || v === 'compact') return v;
  return 'json';
}
