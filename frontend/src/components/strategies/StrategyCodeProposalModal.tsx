import { CodeBlock } from '@/components/common/CodeBlock';
import { Button, Modal, ModalBody, ModalFooter, ModalHeader } from '@/components/ui';

interface StrategyCodeProposalModalProps {
  isOpen: boolean;
  title: string;
  summary?: string;
  proposedCode: string;
  isApplying: boolean;
  confirmLabel: string;
  continueLabel: string;
  onClose: () => void;
  onConfirm: () => void;
}

export function StrategyCodeProposalModal({
  isOpen,
  title,
  summary,
  proposedCode,
  isApplying,
  confirmLabel,
  continueLabel,
  onClose,
  onConfirm,
}: StrategyCodeProposalModalProps) {
  return (
    <Modal isOpen={isOpen} onClose={onClose} size="2xl" fullViewport>
      <ModalHeader onClose={onClose}>{title}</ModalHeader>
      <ModalBody>
        {summary ? (
          <p className="mb-4 text-sm text-gray-500 dark:text-gray-400">{summary}</p>
        ) : null}
        <CodeBlock
          code={proposedCode}
          language="python"
          showLineNumbers
          showCopyButton
          maxHeight="70vh"
        />
      </ModalBody>
      <ModalFooter>
        <Button variant="outline" onClick={onClose}>
          {continueLabel}
        </Button>
        <Button onClick={onConfirm} disabled={isApplying}>
          {isApplying ? confirmLabel : confirmLabel}
        </Button>
      </ModalFooter>
    </Modal>
  );
}
