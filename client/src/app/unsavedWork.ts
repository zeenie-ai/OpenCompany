/**
 * The editor keeps its working copy of one workflow in the app store.
 * Everything that replaces it with another workflow (the mode switch, the
 * workflow sidebar, New) settles its unsaved changes first: they are saved
 * when the auto-save preference is on (the default) and asked about
 * otherwise. The editor's Resume and Apply All save them too, before the
 * server applies the saved workflow to the started one.
 */

import { toast } from 'sonner';
import { useAppStore } from '../store/useAppStore';
import { useWorkflowSettingsStore } from '../stores/workflowSettingsStore';

/** Keep, save, or refuse the editor's unsaved work before another workflow
 *  replaces it. False means the replacement must not happen. Pass the
 *  workflow about to open; reopening the current one settles nothing. */
export async function settleUnsavedWork(nextWorkflowId?: string): Promise<boolean> {
  const { currentWorkflow, hasUnsavedChanges, saveWorkflow } = useAppStore.getState();
  if (!hasUnsavedChanges || !currentWorkflow || currentWorkflow.id === nextWorkflowId) return true;
  const autoSave = useWorkflowSettingsStore.getState().settings.autoSave;
  if (!autoSave && !window.confirm(`Save your changes to "${currentWorkflow.name}" before opening another workflow?`)) {
    return false;
  }
  const outcome = await saveWorkingCopy(currentWorkflow.name, saveWorkflow);
  if (outcome === 'changed') {
    toast.error(`"${currentWorkflow.name}" changed while it was saving. Save it again before opening another workflow.`);
  }
  return outcome === 'saved';
}

/** Save the editor's unsaved work before the editor asks the server to apply
 *  what is saved to a started workflow (Resume, Apply All). The server
 *  applies the saved graph, and Start runs the canvas without saving it, so
 *  with unsaved work the older saved graph would replace the running one.
 *  False means nothing must be applied; the user has been told why. */
export async function saveBeforeApply(): Promise<boolean> {
  const { currentWorkflow, hasUnsavedChanges, saveWorkflow } = useAppStore.getState();
  if (!hasUnsavedChanges || !currentWorkflow) return true;
  if (!useWorkflowSettingsStore.getState().settings.autoSave) {
    toast.info(`Save "${currentWorkflow.name}" to apply your changes to the started workflow.`);
    return false;
  }
  const outcome = await saveWorkingCopy(currentWorkflow.name, saveWorkflow);
  if (outcome === 'changed') {
    toast.info(`"${currentWorkflow.name}" changed while it was saving. Save it to apply those changes.`);
  }
  return outcome === 'saved';
}

/** Save the working copy. `failed` has already told the user why; `changed`
 *  means it was edited again while the save was in flight, so the save does
 *  not hold everything. */
async function saveWorkingCopy(name: string, saveWorkflow: () => Promise<boolean>): Promise<'saved' | 'failed' | 'changed'> {
  let saved: boolean;
  try {
    saved = await saveWorkflow();
  } catch (error) {
    console.error('[Shell] Failed to save the workflow:', error);
    toast.error(`Could not save "${name}". Your changes are still open in the editor.`);
    return 'failed';
  }
  if (!saved) return 'failed';
  return useAppStore.getState().hasUnsavedChanges ? 'changed' : 'saved';
}
