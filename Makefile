SUBMODULE_URL=git@github.com:dhanarkusuma/evaluation-ddi-rag.git
SUBMODULE_PATH=evaluation
SUBMODULE_BRANCH=main

.PHONY: help app-run sync-audit-data lint format typecheck check \
        add-submodule submodule-sync submodule-update submodule-status submodule-remove \
        infra-up infra-down infra-logs test \
        predict-status predict predict-verify eval-deterministic \
        judge-status judge-dry-run judge eval-final audit-export audit-score

help:
	@echo "Human Audit Web App Commands:"
	@echo "  make app-run             - Start Streamlit human audit web application"
	@echo "  make sync-audit-data     - Copy blinded human_audit.csv from submodule to data/reports/ for cloud deploy"
	@echo "  make lint                - Run ruff lint and format checks"
	@echo "  make format              - Auto-format code with ruff"
	@echo "  make typecheck           - Run pyright static type checker"
	@echo "  make test                - Run pytest suite"
	@echo "  make check               - Run lint + typecheck + test"
	@echo ""
	@echo "Infrastructure Commands:"
	@echo "  make infra-up            - Start Milvus infrastructure containers"
	@echo "  make infra-down          - Stop infrastructure containers"
	@echo "  make infra-logs          - View infrastructure container logs"
	@echo ""
	@echo "Split Evaluation Pipeline Commands (Prediction vs. Blind LLM Judge):"
	@echo "  make predict-status      - Show retrieval & QA generation checkpoint status"
	@echo "  make predict             - Run full prediction pipeline (retrieval + generation + verify)"
	@echo "  make predict-verify      - Validate prediction completeness & emit prediction_manifest.json"
	@echo '  make eval-deterministic  - Run $$0 deterministic Layer 1-2 preview report'
	@echo "  make judge-status        - Show Blind LLM Judge & Human Audit status (Zero Docker)"
	@echo "  make judge-dry-run       - Run preflight hash validation & Judge token estimate (0 API calls)"
	@echo "  make judge               - Execute isolated Blind LLM-as-a-Judge auditing"
	@echo "  make eval-final          - Assemble final comparative report offline with Judge results"
	@echo "  make audit-export        - Export 50-sample blinded human_audit.csv"
	@echo "  make audit-score         - Score completed human_audit.csv against Judge (Cohen's kappa)"
	@echo ""
	@echo "Dataset & Git Submodule Commands:"
	@echo "  make add-submodule"
	@echo "  make submodule-update"
	@echo "  make submodule-sync"
	@echo "  make submodule-status"
	@echo "  make submodule-remove MODULE_PATH=<path>"
	@echo ""

infra-up:
	docker compose --profile ui up -d

infra-down:
	docker compose down

infra-logs:
	docker compose logs -f

app-run:
	uv run streamlit run app.py

sync-audit-data:
	@RUN_ID="$${RUN:-$$(grep -E '^RUN=' .env 2>/dev/null | head -n 1 | cut -d '=' -f2- | tr -d '"' | tr -d "'" | xargs)}"; \
	if [ -z "$$RUN_ID" ]; then echo "ERROR: RUN is required (pass RUN=<run_id> or set RUN in .env)"; exit 1; fi; \
	SRC="evaluation/reports/$$RUN_ID/human_audit.csv"; \
	DST="data/reports/$$RUN_ID/human_audit.csv"; \
	if [ ! -f "$$SRC" ]; then echo "ERROR: Source CSV not found at $$SRC"; exit 1; fi; \
	mkdir -p "data/reports/$$RUN_ID"; \
	cp "$$SRC" "$$DST"; \
	echo "Synced blinded audit CSV: $$SRC -> $$DST"

lint:
	uv run ruff check src tests app.py
	uv run ruff format --check src tests app.py

format:
	uv run ruff format src tests app.py
	uv run ruff check --fix src tests app.py

typecheck:
	uv run pyright

test:
	uv run pytest -v

check: lint typecheck test

# Add a new submodule
add-submodule:
	git submodule add -b "$(SUBMODULE_BRANCH)" "$(SUBMODULE_URL)" "$(SUBMODULE_PATH)"
	git submodule update

# Synchronize submodule URLs with .gitmodules
submodule-sync:
	git submodule sync

submodule-update:
	git submodule update --remote --merge

# Show submodule status
submodule-status:
	git submodule status

# Remove a submodule
submodule-remove:
	@test -n "$(MODULE_PATH)" || (echo "ERROR: MODULE_PATH is required"; exit 1)
	git rm "$(MODULE_PATH)"
	@echo "Submodule removed. Don't forget to commit the changes."
