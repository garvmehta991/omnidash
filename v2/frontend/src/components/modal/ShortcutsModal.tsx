import React from 'react';
import { Modal } from '../ui/Modal';
import { Button } from '../ui/Primitives';

interface ShortcutsModalProps {
  isOpen: boolean;
  onClose: () => void;
  onOpenReference?: () => void;
}

const GROUPS = [
  {
    title: 'Navigation',
    items: [
      { label: 'Dashboard', keys: 'Alt + 1' },
      { label: 'Profile & Projects', keys: 'Alt + 2' },
      { label: 'Practice Arena', keys: 'Alt + 3' },
      { label: 'Drive Vault', keys: 'Alt + 4' },
      { label: 'Connections & Settings', keys: 'Alt + 5' },
      { label: 'Switch Tabs (Prev / Next)', keys: '[ / ]' },
    ],
  },
  {
    title: 'Global Controls',
    items: [
      { label: 'Search & Command Palette', keys: 'Ctrl + K' },
      { label: 'Daily Commitments', keys: 'r' },
      { label: 'Keyboard Shortcuts', keys: '? / F1' },
      { label: 'Close Modal / Dialog', keys: 'Esc' },
    ],
  },
  {
    title: 'Arena & Reader',
    items: [
      { label: 'Start / Pause Focus Timer', keys: 'Space' },
      { label: 'Toggle Zen Mode', keys: 'Z' },
      { label: 'PDF Page Navigation', keys: '← / →' },
      { label: 'Reader Zoom', keys: '+ / -' },
    ],
  },
];

export const ShortcutsModal: React.FC<ShortcutsModalProps> = ({
  isOpen,
  onClose,
  onOpenReference,
}) => {
  return (
    <Modal
      isOpen={isOpen}
      onClose={onClose}
      title="Keyboard Shortcuts"
      subtitle="Quick navigation and tool controls across OmniDash"
      maxWidthClass="max-w-lg"
      footer={
        <>
          {onOpenReference && (
            <Button
              variant="tonal"
              size="sm"
              onClick={() => {
                onClose();
                onOpenReference();
              }}
            >
              Open Help &amp; Settings
            </Button>
          )}
          <Button variant="primary" size="sm" onClick={onClose}>
            Done
          </Button>
        </>
      }
    >
      <div className="space-y-5">
        {GROUPS.map((group) => (
          <div key={group.title}>
            <h3 className="mb-2 text-xs font-semibold uppercase tracking-wider text-[var(--text-dim)]">
              {group.title}
            </h3>
            <div className="divide-y divide-[var(--line)] rounded-2xl bg-[var(--surface)] border border-[var(--line-hi)] overflow-hidden">
              {group.items.map((item) => (
                <div
                  key={item.label}
                  className="flex items-center justify-between px-4 py-2.5 text-sm"
                >
                  <span className="text-[var(--text)]">{item.label}</span>
                  <kbd className="rounded-md bg-[var(--surface-2)] border border-[var(--line-hi)] px-2 py-0.5 text-xs font-mono text-[var(--text-muted)]">
                    {item.keys}
                  </kbd>
                </div>
              ))}
            </div>
          </div>
        ))}
      </div>
    </Modal>
  );
};
