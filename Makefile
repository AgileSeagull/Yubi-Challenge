PYTHON ?= python3
.PHONY: run test bench desk
run:
	@$(PYTHON) -m compileall -q src
	@$(PYTHON) -m src examples/book.jsonl
test:
	@$(PYTHON) -m unittest discover -v
bench:
	@$(PYTHON) -m benchmarks.run
desk:
	@$(PYTHON) -m src --serve

.PHONY: prepare packet
prepare:
	@$(PYTHON) tools/submission.py prepare
packet:
	@$(PYTHON) tools/submission.py packet

.PHONY: freeze verify
freeze:
	@$(PYTHON) tools/submission.py freeze
verify:
	@$(PYTHON) tools/submission.py verify
