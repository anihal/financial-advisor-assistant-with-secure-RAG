import { create } from 'zustand';
import type { ActionType, DocumentOut, Message } from '../types';

// ---------------------------------------------------------------------------
// State shape
// ---------------------------------------------------------------------------
interface StoreState {
  // ── Chat ─────────────────────────────────────────────────────────────────
  messages: Message[];
  activeActionType: ActionType;

  addMessage: (msg: Message) => void;
  /** Partially update a message identified by id (used to patch loading → response). */
  updateMessage: (id: string, patch: Partial<Message>) => void;
  clearMessages: () => void;
  setActiveActionType: (type: ActionType) => void;

  // ── Documents ─────────────────────────────────────────────────────────────
  documents: DocumentOut[];
  /** UUIDs of documents the user has selected for scoped retrieval. */
  selectedDocumentIds: string[];

  setDocuments: (docs: DocumentOut[]) => void;
  addDocument: (doc: DocumentOut) => void;
  removeDocument: (id: string) => void;
  toggleDocumentSelection: (id: string) => void;
  clearDocumentSelection: () => void;
}

// ---------------------------------------------------------------------------
// Store
// ---------------------------------------------------------------------------
const useStore = create<StoreState>()((set) => ({
  // ── Chat defaults ─────────────────────────────────────────────────────────
  messages: [],
  activeActionType: 'query',

  addMessage: (msg) =>
    set((s) => ({ messages: [...s.messages, msg] })),

  updateMessage: (id, patch) =>
    set((s) => ({
      messages: s.messages.map((m) => (m.id === id ? { ...m, ...patch } : m)),
    })),

  clearMessages: () => set({ messages: [] }),

  setActiveActionType: (type) => set({ activeActionType: type }),

  // ── Document defaults ─────────────────────────────────────────────────────
  documents: [],
  selectedDocumentIds: [],

  setDocuments: (docs) => set({ documents: docs }),

  addDocument: (doc) =>
    set((s) => ({ documents: [doc, ...s.documents] })),

  removeDocument: (id) =>
    set((s) => ({
      documents: s.documents.filter((d) => d.id !== id),
      selectedDocumentIds: s.selectedDocumentIds.filter((sid) => sid !== id),
    })),

  toggleDocumentSelection: (id) =>
    set((s) => ({
      selectedDocumentIds: s.selectedDocumentIds.includes(id)
        ? s.selectedDocumentIds.filter((sid) => sid !== id)
        : [...s.selectedDocumentIds, id],
    })),

  clearDocumentSelection: () => set({ selectedDocumentIds: [] }),
}));

export default useStore;
