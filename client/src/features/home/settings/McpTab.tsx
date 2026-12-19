/**
 * Settings > MCP server: how the AI apps the owner already uses (Claude,
 * ChatGPT, Cursor) connect to talk to their employees. The panel is the one
 * Dev's Settings panel shows, unchanged.
 */

import { McpAccessPanel } from '@/components/ui/McpAccessPanel';

export function McpTab() {
  return (
    <div className="flex max-w-170 flex-col gap-5 px-8 pt-7 pb-8">
      <div data-stagger className="flex flex-col gap-1 pr-9">
        <h2 className="text-xl font-semibold tracking-[-0.01em] text-fg-default">MCP server</h2>
        <p className="text-sm text-pretty text-fg-muted">Talk to your employees from the AI apps you already use.</p>
      </div>
      <div data-stagger>
        <McpAccessPanel />
      </div>
    </div>
  );
}

export default McpTab;
