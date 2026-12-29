# Security

FREYM reads only explicitly given regular CSV files and writes a new output directory. It does not execute values from CSV or make network requests. Reports may contain process names/PIDs, input hashes and swapchain identifiers; review before sharing. A CSV can be inaccurate or hostile. The size and row caps bound work but are not a hard memory budget; avoid processing untrusted files on resource-constrained systems. SHA-256 binds exact input bytes, not the truthfulness of a capture. Report bugs with synthetic reproducer files and avoid sharing personal/private capture data.
