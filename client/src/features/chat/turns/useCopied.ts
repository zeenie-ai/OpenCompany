/**
 * Copy text, and say so for a moment ("Copied", a check) on the button that
 * did it. A clipboard the page may not write to (a page not served over
 * https, or a browser that refuses) copies nothing, and `failed` says so
 * until the next try. The chat's buttons leave that unsaid, since its text
 * stays on the page; a caller whose text is shown once reads it.
 */

import { useCallback, useEffect, useState } from 'react';

export const COPIED_MS = 1600;

export function useCopied(): [copied: boolean, copy: (text: string) => void, failed: boolean] {
  const [copied, setCopied] = useState(false);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    if (!copied) return;
    const timer = window.setTimeout(() => setCopied(false), COPIED_MS);
    return () => window.clearTimeout(timer);
  }, [copied]);
  const copy = useCallback((text: string) => {
    const written = navigator.clipboard?.writeText(text);
    if (!written) {
      setFailed(true);
      return;
    }
    void written.then(
      () => {
        setFailed(false);
        setCopied(true);
      },
      () => setFailed(true),
    );
  }, []);
  return [copied, copy, failed];
}
