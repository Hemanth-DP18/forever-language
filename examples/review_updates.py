"""Host-side example: review and explicitly approve a Forever update."""
from pathlib import Path
from tempfile import TemporaryDirectory

from forever.updates import UpdateManager

with TemporaryDirectory() as folder:
    project = Path(folder)
    (project / "hello.fr").write_text('print "Hello from v0.9"\n', encoding="utf-8")

    updates = UpdateManager(project)
    proposal = updates.propose("hello.fr", 'print "Updated safely"\n')

    # Review the exact change before deciding.
    print(updates.review(proposal))

    # This approval is a host-side decision, not a Forever language command.
    receipt = updates.apply(proposal, approved=True)
    print((project / "hello.fr").read_text(encoding="utf-8"))

    # A host can restore the previous version using the receipt.
    updates.rollback(receipt)
