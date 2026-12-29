/**
 * saveBeforeApply: the editor saves its unsaved work before the server
 * applies the saved workflow to a started one (Resume, Apply All). Start runs
 * the canvas without saving it, so with unsaved work the older saved graph
 * would replace the running one.
 */

import { beforeEach, describe, expect, it, vi } from 'vitest';

vi.mock('../../services/workflowApi', () => ({
  workflowApi: { getAllWorkflows: vi.fn(), getWorkflow: vi.fn(), saveWorkflow: vi.fn(), deleteWorkflow: vi.fn() },
}));

const toastInfo = vi.fn();
const toastError = vi.fn();
vi.mock('sonner', () => ({
  toast: { error: (...a: unknown[]) => toastError(...a), info: (...a: unknown[]) => toastInfo(...a), success: vi.fn(), warning: vi.fn() },
}));

import { useAppStore } from '../../store/useAppStore';
import { useWorkflowSettingsStore } from '../../stores/workflowSettingsStore';
import { defaultSettings } from '../../components/ui/settingsPanel/schema';
import { saveBeforeApply } from '../unsavedWork';

type SaveOutcome = 'saved' | 'failed' | 'changedWhileSaving' | 'throws';

function setEditor(unsaved: boolean, save: SaveOutcome = 'saved') {
  const saveWorkflow = vi.fn(async () => {
    if (save === 'throws') throw new Error('offline');
    if (save === 'failed') return false;
    // A newer edit keeps the changes marked unsaved after a good save.
    if (save === 'saved') useAppStore.setState({ hasUnsavedChanges: false });
    return true;
  });
  useAppStore.setState({
    currentWorkflow: { id: 'a', name: 'Billing', slug: 'Billing_1', nodes: [], edges: [], createdAt: new Date(), lastModified: new Date() },
    hasUnsavedChanges: unsaved,
    saveWorkflow,
  });
  return saveWorkflow;
}

beforeEach(() => {
  toastInfo.mockReset();
  toastError.mockReset();
  useWorkflowSettingsStore.setState({ settings: { ...defaultSettings } });
});

describe('saveBeforeApply', () => {
  it('has nothing to save when the canvas is saved', async () => {
    const saveWorkflow = setEditor(false);
    await expect(saveBeforeApply()).resolves.toBe(true);
    expect(saveWorkflow).not.toHaveBeenCalled();
  });

  it('saves unsaved work, so the saved workflow is what the canvas shows', async () => {
    const saveWorkflow = setEditor(true);
    await expect(saveBeforeApply()).resolves.toBe(true);
    expect(saveWorkflow).toHaveBeenCalledOnce();
    expect(useAppStore.getState().hasUnsavedChanges).toBe(false);
  });

  it.each(['failed', 'throws'] as const)('applies nothing when the save %s', async (save) => {
    setEditor(true, save);
    await expect(saveBeforeApply()).resolves.toBe(false);
  });

  it('applies nothing when the canvas changed while it was saving, and says so', async () => {
    setEditor(true, 'changedWhileSaving');
    await expect(saveBeforeApply()).resolves.toBe(false);
    expect(toastInfo).toHaveBeenCalledWith('"Billing" changed while it was saving. Save it to apply those changes.');
  });

  it('does not save by itself with auto-save off, and says what to do', async () => {
    const saveWorkflow = setEditor(true);
    useWorkflowSettingsStore.setState({ settings: { ...defaultSettings, autoSave: false } });
    await expect(saveBeforeApply()).resolves.toBe(false);
    expect(saveWorkflow).not.toHaveBeenCalled();
    expect(toastInfo).toHaveBeenCalledWith('Save "Billing" to apply your changes to the started workflow.');
  });
});
