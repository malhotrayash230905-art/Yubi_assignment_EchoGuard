IMAGE_NAME ?= echoguard:latest
PORT ?= 8000

.PHONY: run build test benchmark dev-backend dev-frontend build-frontend clean

build:
	docker build -t $(IMAGE_NAME) .

run: build
	@echo "Starting EchoGuard at http://localhost:$(PORT)"
	docker run --rm -p $(PORT):8000 --name echoguard-console $(IMAGE_NAME)

test:
	python -m pytest

benchmark:
	python scripts/generate_dataset.py --count 100000 --seed 42 --output data/benchmark_100k.jsonl
	python scripts/benchmark.py --count 100000 --seed 42 --dataset data/benchmark_100k.jsonl --output benchmarks/latest_benchmark.json

build-frontend:
	cd src/frontend && npm ci && npm run build

dev-backend:
	PYTHONPATH=src/backend uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

dev-frontend:
	cd src/frontend && npm run dev

clean:
	rm -rf .pytest_cache data/echoguard.db* data/benchmark_100k.jsonl src/frontend/dist
