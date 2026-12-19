/* eslint-disable react-refresh/only-export-components -- file mixes component + helper exports. */
import React, { useEffect } from 'react';
import { toast } from 'sonner';
import {
  Settings as SettingsIcon,
  Monitor,
  Save,
  Brain,
  Cpu,
  RotateCcw,
  X,
  Volume2,
} from 'lucide-react';
import { useAppStore } from '../../store/useAppStore';

import { Button } from '@/components/ui/button';
import { Switch } from '@/components/ui/switch';
import { Slider } from '@/components/ui/slider';
import { Input } from '@/components/ui/input';
import { AccountCard } from '@/components/ui/AccountCard';
import { CostPanel } from '@/components/ui/CostPanel';
import { McpAccessPanel } from '@/components/ui/McpAccessPanel';
import Modal from './Modal';
import {
  useUserSettingsQuery,
  useSaveUserSettingsMutation,
} from '../../hooks/useUserSettingsQuery';
import {
  workflowSettingsSchema,
  changedRow,
  defaultSettings,
  fromServerRow,
  toServerRow,
  TOOL_RESULT_MAX_CHARS_RANGE,
  type WorkflowSettings,
} from './settingsPanel/schema';

export type { WorkflowSettings } from './settingsPanel/schema';
export { defaultSettings } from './settingsPanel/schema';

interface SettingsPanelProps {
  isOpen: boolean;
  onClose: () => void;
  settings: WorkflowSettings;
  onSettingsChange: (settings: WorkflowSettings) => void;
}

// ---------------------------------------------------------------------------
// Reusable row + section primitives
// ---------------------------------------------------------------------------

type SectionTone = 'agent' | 'model' | 'workflow' | 'tool';

const TONE_CLASSES: Record<SectionTone, string> = {
  agent:    'bg-node-agent-soft text-node-agent-ink',
  model:    'bg-node-model-soft text-node-model-ink',
  workflow: 'bg-node-workflow-soft text-node-workflow-ink',
  tool:     'bg-node-tool-soft text-node-tool-ink',
};

/** The Tool Result Limit slider shows and edits characters in thousands. */
const toThousands = (chars: number): number => Math.round(chars / 1000);

interface SectionProps {
  title: string;
  Icon: React.ElementType;
  tone: SectionTone;
  children: React.ReactNode;
}

const Section: React.FC<SectionProps> = ({ title, Icon, tone, children }) => (
  // bg-bg-elevated + border-default — settings sections are elevated
  // cards stacked inside the modal body. font-display + tracking give
  // section headers the theme's display type.
  <div className="mb-4 rounded-md border border-border-default bg-bg-elevated p-4">
    <div className="mb-4 flex items-center gap-2 border-b border-border-default pb-3">
      <div className={`flex h-8 w-8 items-center justify-center rounded-md ${TONE_CLASSES[tone]}`}>
        <Icon className="h-4 w-4" />
      </div>
      <div className="font-display text-base font-semibold tracking-[var(--type-tracking-display)] text-fg-default [text-transform:var(--type-uppercase)]">
        {title}
      </div>
    </div>
    {children}
  </div>
);

interface RowProps {
  label: string;
  description: string;
  children: React.ReactNode;
}

const Row: React.FC<RowProps> = ({ label, description, children }) => (
  <div className="flex items-center justify-between py-2">
    <div className="flex-1">
      <div className="text-sm font-medium text-fg-default">{label}</div>
      <div className="mt-0.5 text-xs text-fg-muted">{description}</div>
    </div>
    {children}
  </div>
);

// ---------------------------------------------------------------------------
// Main panel
// ---------------------------------------------------------------------------

const SettingsPanel: React.FC<SettingsPanelProps> = ({
  isOpen,
  onClose,
  settings,
  onSettingsChange,
}) => {
  const settingsQuery = useUserSettingsQuery();
  const saveMutation = useSaveUserSettingsMutation();
  const isLoading = settingsQuery.isLoading;
  const isSaving = saveMutation.isPending;

  // Sound preference lives in the global UI store (not the per-user
  // server settings row) because it's gated by browser autoplay policy
  // and persists locally only.
  const soundEnabled = useAppStore((s) => s.soundEnabled);
  const setSoundEnabled = useAppStore((s) => s.setSoundEnabled);

  // Hydrate Dashboard's controlled state from the cached settings row
  // exactly once per open. The query is shared with useOnboarding so
  // cross-component reads stay in sync.
  useEffect(() => {
    if (!isOpen || !settingsQuery.data) return;
    onSettingsChange(fromServerRow(settingsQuery.data));
    // onSettingsChange identity may change every parent render; only
    // re-hydrate when the modal opens or fresh data lands.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isOpen, settingsQuery.data]);

  const persist = async (next: WorkflowSettings, withToast: boolean, previous?: WorkflowSettings) => {
    // Validate before persisting so an out-of-range field never reaches
    // the server. Surface zod errors as a toast and refuse the save.
    const parsed = workflowSettingsSchema.safeParse(next);
    if (!parsed.success) {
      const message = parsed.error.issues[0]?.message ?? 'Invalid settings';
      toast.error(message);
      return;
    }
    // A change and Save send only what differs from `previous`, so a window
    // whose copy is stale never writes back what another window saved (Home's
    // Profile shows Generated UI too). Reset sends the whole row.
    const row = previous ? changedRow(previous, parsed.data) : toServerRow(parsed.data);
    try {
      if (Object.keys(row).length > 0) await saveMutation.mutateAsync(row);
      if (withToast) toast.success('Settings saved successfully');
    } catch (error) {
      console.error('[SettingsPanel] Failed to save settings:', error);
      if (withToast) toast.error('Failed to save settings');
    }
  };

  const handleChange = (key: keyof WorkflowSettings, value: number | boolean) => {
    const next = { ...settings, [key]: value } as WorkflowSettings;
    onSettingsChange(next);
    void persist(next, false, settings);
  };

  const handleReset = async () => {
    onSettingsChange(defaultSettings);
    await persist(defaultSettings, true);
  };

  // Every change saves itself, so Save sends only what the loaded settings
  // don't hold yet, and waits until they have loaded.
  const handleSave = async () => {
    if (!settingsQuery.data) return;
    await persist(settings, true, fromServerRow(settingsQuery.data));
  };

  const headerActions = (
    <div className="flex items-center gap-4">
      <div className="flex items-center gap-2 font-display text-[15px] font-semibold tracking-[var(--type-tracking-display)] text-fg-default [text-transform:var(--type-uppercase)]">
        <SettingsIcon className="h-4 w-4" />
        <span>Settings</span>
      </div>
      <div className="flex items-center gap-2">
        {/* Save is the panel's one primary action; Reset and Close are neutral. */}
        <Button
          variant="quiet" className="h-8 gap-1.5 border-border-default px-3 font-semibold text-fg-default"
          onClick={handleReset}
          disabled={isSaving}
          title="Reset to default settings"
        >
          <RotateCcw className="h-3 w-3" />
          Reset
        </Button>
        <Button
          variant="invert"
          className="h-8 gap-1.5 px-3 font-semibold"
          onClick={handleSave}
          disabled={isSaving || !settingsQuery.data}
          title="Save settings"
        >
          <Save className="h-3 w-3" />
          {isSaving ? 'Saving...' : 'Save'}
        </Button>
        <Button variant="quiet" className="h-8 gap-1.5 border-border-default px-3 font-semibold text-fg-default" onClick={onClose} title="Close settings">
          <X className="h-3 w-3" />
          Close
        </Button>
      </div>
    </div>
  );

  return (
    <Modal
      isOpen={isOpen}
      onClose={onClose}
      title="Settings"
      maxWidth="95vw"
      maxHeight="95vh"
      headerActions={headerActions}
    >
      <div className="flex h-full flex-col">
        <div
          className={`flex-1 overflow-auto p-4 transition-opacity ${isLoading ? 'opacity-60' : 'opacity-100'}`}
        >
          {/* Account: the same card as Home > Settings > Profile. Shown only
              where the app asks for its owner's account (the desktop app). */}
          <AccountCard className="mb-4" />

          {/* UI Defaults */}
          <Section title="UI Defaults" Icon={Monitor} tone="agent">
            <Row
              label="Sidebar Open by Default"
              description="Show the sidebar panel when the application starts"
            >
              <Switch
                checked={settings.sidebarDefaultOpen}
                onCheckedChange={(checked) => handleChange('sidebarDefaultOpen', checked)}
                disabled={isSaving}
              />
            </Row>
            <Row
              label="Component Palette Open by Default"
              description="Show the component palette when the application starts"
            >
              <Switch
                checked={settings.componentPaletteDefaultOpen}
                onCheckedChange={(checked) => handleChange('componentPaletteDefaultOpen', checked)}
                disabled={isSaving}
              />
            </Row>
            <Row
              label="Console Panel Open by Default"
              description="Show the console/chat panel at the bottom when the application starts"
            >
              <Switch
                checked={settings.consolePanelDefaultOpen}
                onCheckedChange={(checked) => handleChange('consolePanelDefaultOpen', checked)}
                disabled={isSaving}
              />
            </Row>
            <Row
              label="Auto-add Skill for Connected Tools"
              description="When a tool node is connected to an AI agent, automatically enable the matching skill in the agent's Master Skill (creating one if needed). Disconnecting the tool disables the skill."
            >
              <Switch
                checked={settings.autoAddSkillForTools}
                onCheckedChange={(checked) => handleChange('autoAddSkillForTools', checked)}
                disabled={isSaving}
              />
            </Row>
            <Row
              label="Auto-Rebind Tools After Canvas Changes"
              description="When an agent's Agent Builder tool spawns new tools/skills/teammates mid-run, immediately rebind the LLM so the new wiring is callable in the same turn. Disable to require a Run-stop-Run cycle before the LLM can call the new tool."
            >
              <Switch
                checked={settings.autoRebindToolsAfterCanvasChange}
                onCheckedChange={(checked) => handleChange('autoRebindToolsAfterCanvasChange', checked)}
                disabled={isSaving}
              />
            </Row>
            <Row
              label="Generated UI"
              description="Lets agents show forms and buttons in chat (the Show UI node) and suggest follow-up questions, and lets Home draw a setup screen for each hire. Uses more tokens. Same switch as Home > Settings > Profile."
            >
              <Switch
                checked={settings.generatedUi}
                onCheckedChange={(checked) => handleChange('generatedUi', checked)}
                disabled={isSaving}
              />
            </Row>
          </Section>

          {/* Auto-save */}
          <Section title="Auto-save" Icon={Save} tone="model">
            <Row
              label="Enable Auto-save"
              description="Automatically save the workflow at regular intervals"
            >
              <Switch
                checked={settings.autoSave}
                onCheckedChange={(checked) => handleChange('autoSave', checked)}
                disabled={isSaving}
              />
            </Row>

            {settings.autoSave && (
              <Row
                label="Auto-save Interval"
                description="How often to auto-save (10-300 seconds)"
              >
                <div className="relative w-24">
                  <Input
                    type="number"
                    min={10}
                    max={300}
                    step={5}
                    value={settings.autoSaveInterval}
                    onChange={(e) => handleChange('autoSaveInterval', Number(e.target.value) || 30)}
                    disabled={isSaving}
                    className="pr-6"
                  />
                  <span className="pointer-events-none absolute top-1/2 right-2 -translate-y-1/2 text-xs text-fg-muted">
                    s
                  </span>
                </div>
              </Row>
            )}
          </Section>

          {/* Memory & Compaction */}
          <Section title="Memory & Compaction" Icon={Brain} tone="agent">
            <Row
              label="Default Window Size"
              description="Number of message pairs to keep in short-term memory (1-100)"
            >
              <Input
                type="number"
                min={1}
                max={100}
                step={1}
                value={settings.memoryWindowSize}
                onChange={(e) => handleChange('memoryWindowSize', Number(e.target.value) || 100)}
                disabled={isSaving}
                className="w-20"
              />
            </Row>

            <div className="my-1 border-b border-border-default" />

            <div className="py-2">
              <div className="mb-2 flex items-center justify-between">
                <div className="flex-1">
                  <div className="text-sm font-medium text-fg-default">Compaction Ratio</div>
                  <div className="mt-0.5 text-xs text-fg-muted">
                    Fraction of context window that triggers memory compaction
                  </div>
                </div>
                <span className="min-w-[42px] text-right text-sm font-semibold text-node-model-ink">
                  {Math.round(settings.compactionRatio * 100)}%
                </span>
              </div>
              <Slider
                min={5}
                max={95}
                step={5}
                value={[Math.round(settings.compactionRatio * 100)]}
                onValueChange={(value) => handleChange('compactionRatio', (value[0] ?? 80) / 100)}
                disabled={isSaving}
                className="my-3"
              />
              <div className="flex justify-between text-[10px] text-fg-muted">
                <span>5%</span>
                <span>50%</span>
                <span>95%</span>
              </div>
              <div className="mt-1 text-xs leading-snug text-fg-muted">
                Lower = compact sooner (saves tokens, loses detail). Higher = compact later (preserves context, uses more tokens).
              </div>
            </div>

            <div className="my-1 border-b border-border-default" />

            <div className="py-2">
              <div className="mb-2 flex items-center justify-between">
                <div className="flex-1">
                  <div className="text-sm font-medium text-fg-default">Tool Result Limit</div>
                  <div className="mt-0.5 text-xs text-fg-muted">
                    Most characters one tool call can add to an agent's conversation
                  </div>
                </div>
                <span className="min-w-[42px] text-right text-sm font-semibold text-node-model-ink">
                  {toThousands(settings.toolResultMaxChars)}K
                </span>
              </div>
              <Slider
                min={toThousands(TOOL_RESULT_MAX_CHARS_RANGE.min)}
                max={toThousands(TOOL_RESULT_MAX_CHARS_RANGE.max)}
                step={toThousands(TOOL_RESULT_MAX_CHARS_RANGE.step)}
                value={[toThousands(settings.toolResultMaxChars)]}
                onValueChange={(value) =>
                  handleChange(
                    'toolResultMaxChars',
                    value[0] === undefined ? defaultSettings.toolResultMaxChars : value[0] * 1000,
                  )
                }
                disabled={isSaving}
                className="my-3"
              />
              <div className="flex justify-between text-[10px] text-fg-muted">
                <span>{toThousands(TOOL_RESULT_MAX_CHARS_RANGE.min)}K</span>
                <span>{toThousands(defaultSettings.toolResultMaxChars)}K</span>
                <span>{toThousands(TOOL_RESULT_MAX_CHARS_RANGE.max)}K</span>
              </div>
              <div className="mt-1 text-xs leading-snug text-fg-muted">
                Longer results are cut before the agent reads them, with a note asking it to narrow the request. Answers from delegated agents, skills and Task Manager are never cut.
              </div>
            </div>

            <div className="my-1 border-b border-border-default" />

            <Row
              label="AI Agent Max Steps"
              description="Hard cap on the agent loop's LLM-iteration count per run. The token-based compaction threshold is usually the real termination signal; this is the safety backstop."
            >
              <Input
                type="number"
                min={1}
                max={5000}
                step={10}
                value={settings.agentRecursionLimit}
                onChange={(e) => handleChange('agentRecursionLimit', Number(e.target.value) || 200)}
                disabled={isSaving}
                className="w-24"
              />
            </Row>
          </Section>

          {/* Cost: the same panel as Home > Settings > Billing. It reads and
              saves on its own, apart from this panel's Save and Reset. */}
          <div className="mb-4">
            <CostPanel />
          </div>

          {/* MCP server: the same panel as Home > Settings > MCP server.
              It reads and saves on its own too. */}
          <div className="mb-4">
            <McpAccessPanel />
          </div>

          {/* Process Manager */}
          <Section title="Process Manager" Icon={Cpu} tone="workflow">
            <Row
              label="Max Concurrent Processes"
              description="Maximum number of running processes per workflow (1-50)"
            >
              <Input
                type="number"
                min={1}
                max={50}
                step={1}
                value={settings.maxProcesses ?? 10}
                onChange={(e) => handleChange('maxProcesses', Number(e.target.value) || 10)}
                disabled={isSaving}
                className="w-20"
              />
            </Row>
          </Section>

          {/* Audio — per-theme WebAudio sound packs. On by default;
              honours browser autoplay policy (engine resumes on first
              user gesture via Sounds.unlock()). */}
          <Section title="Audio" Icon={Volume2} tone="tool">
            <Row
              label="Sound Effects"
              description="Play per-theme click / hover / save / error sounds. Each theme has its own pack (parchment for Light, terminal for Dark). Enabled by default — toggle off if you prefer silence."
            >
              <Switch
                checked={soundEnabled}
                onCheckedChange={setSoundEnabled}
              />
            </Row>
          </Section>
        </div>
      </div>
    </Modal>
  );
};

export default SettingsPanel;
