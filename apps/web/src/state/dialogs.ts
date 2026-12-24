import { create } from 'zustand';

export type DialogName = 'sign-in' | 'account' | 'about';

interface Dialogs {
  open: DialogName | null;
  /** Runs once after a successful sign-in, for example to ask a question again. */
  afterSignIn: (() => void) | null;
  show: (name: DialogName, afterSignIn?: () => void) => void;
  close: () => void;
}

export const useDialogs = create<Dialogs>((set) => ({
  open: null,
  afterSignIn: null,
  show: (open, afterSignIn) => {
    set({ open, afterSignIn: afterSignIn ?? null });
  },
  close: () => {
    set({ open: null, afterSignIn: null });
  },
}));
