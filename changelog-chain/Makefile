.PHONY: install demo sim test bench-real page clean

install:
	python -m pip install -e '.[dev]'

demo:
	smchain demo

# rewrites the committed simulated run
sim:
	smchain demo --out results/sim --page docs/sim.html

test:
	python -m pytest -q

bench-real:
	smchain bench --mode real --limit 100 --out results/real && smchain page --results results/real --out results/real/page.html

page:
	smchain page --results results/real-cpu --out docs/index.html
	smchain page --results results/sim --out docs/sim.html

clean:
	rm -rf data results/latest changelog .pytest_cache
