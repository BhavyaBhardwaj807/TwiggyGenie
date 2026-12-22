import { create } from "zustand";
type Drawer = "nav" | "bag" | null;
export const useUi = create<{
  open: Drawer;
  show: (v: Drawer) => void;
  busy: boolean;
  lock: (b: boolean) => void;
}>((set) => ({
  open: null,
  show: (open) => set({ open }),
  busy: false,
  lock: (busy) => set({ busy }),
}));
