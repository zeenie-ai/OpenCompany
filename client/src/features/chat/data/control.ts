import { useMutation } from '@tanstack/react-query';
import { saveBeforeApply } from '@/app/unsavedWork';
import {
  mergeWorkflowControlStatus,
  useWebSocketActions,
  type SavedChangesResult,
  type WorkflowControlStatus,
} from '@/contexts/WebSocketContext';
import type { RunSnapshot } from '@/lib/agui/reduceRun';
import { useWorkflowControl } from '@/stores/workflowControlStore';

/** Prefer live generation broadcasts while retaining the reload snapshot. */
export function useChatWorkflowControl(workflowId: string | null, run: RunSnapshot | null): WorkflowControlStatus | undefined {
  const latest = useWorkflowControl(workflowId);
  const owned = run?.workflowControl;
  if (owned && latest?.root_execution_id !== owned.root_execution_id) return owned;
  return owned && latest ? mergeWorkflowControlStatus(owned, latest) : owned ?? latest;
}

/** Resume the chat's paused generation. The editor's chat also applies what
 *  was saved while it was paused, as the editor's toolbar Resume does
 *  (`applySaved`), and hears how that went (`onSavedChanges`). */
export function useResumeChatGeneration(
  control: WorkflowControlStatus | undefined,
  onFailed: () => void,
  editor?: { applySaved: boolean; onSavedChanges: (result: SavedChangesResult) => void },
) {
  const { getWorkflowControlStatus, resumeWorkflow } = useWebSocketActions();
  return useMutation({
    mutationFn: async () => {
      if (!control?.workflow_id) throw new Error('missing_control');
      const current = await getWorkflowControlStatus(control.workflow_id);
      if (current.root_execution_id !== control.root_execution_id) throw new Error('control_generation_conflict');
      if (!editor?.applySaved) return resumeWorkflow(control.workflow_id, current.revision);
      // The apply takes the saved workflow, so the editor's unsaved canvas is saved first.
      return resumeWorkflow(control.workflow_id, current.revision, undefined, { applySaved: await saveBeforeApply() });
    },
    onSuccess: (result) => {
      if (result?.saved_changes) editor?.onSavedChanges(result.saved_changes);
    },
    onError: (error) => {
      if (error.message !== 'workflow_control_superseded') onFailed();
    },
  });
}
