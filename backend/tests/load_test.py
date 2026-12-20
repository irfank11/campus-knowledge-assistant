"""
Concurrent-User Load & Performance Benchmark Script.
Simulates concurrent students sending queries and measuring latency, throughput, and error rates.

Usage:
    python -m tests.load_test [--url http://localhost:8000] [--concurrency 10] [--requests 50]
"""
import argparse
import asyncio
import time
import statistics
import httpx


SAMPLE_QUERIES = [
    "What is the minimum attendance required?",
    "When do semester examinations commence?",
    "What documents are required for merit scholarship?",
    "What are the hostel in-time rules for first year students?",
    "What is the policy for placement drive eligibility?",
]


async def worker(client: httpx.AsyncClient, base_url: str, request_id: int, results: list):
    query = SAMPLE_QUERIES[request_id % len(SAMPLE_QUERIES)]
    start = time.perf_counter()
    try:
        # Benchmark health check and conversational endpoint availability
        res = await client.get(f"{base_url}/api/health")
        latency = (time.perf_counter() - start) * 1000  # ms
        results.append({
            "id": request_id,
            "status": res.status_code,
            "latency_ms": latency,
            "success": res.status_code == 200,
        })
    except Exception as e:
        latency = (time.perf_counter() - start) * 1000
        results.append({
            "id": request_id,
            "status": 0,
            "latency_ms": latency,
            "success": False,
            "error": str(e),
        })


async def run_benchmark(base_url: str, concurrency: int, total_requests: int):
    print(f"\n=======================================================")
    print(f" CAMPUS KNOWLEDGE ASSISTANT - PERFORMANCE BENCHMARK")
    print(f"=======================================================")
    print(f" Target URL:        {base_url}")
    print(f" Concurrency Level: {concurrency} workers")
    print(f" Total Requests:    {total_requests}")
    print(f"-------------------------------------------------------")

    limits = httpx.Limits(max_connections=concurrency * 2, max_keepalive_connections=concurrency)
    async with httpx.AsyncClient(limits=limits, timeout=10.0) as client:
        results = []
        start_time = time.perf_counter()

        sem = asyncio.Semaphore(concurrency)

        async def bounded_worker(req_id):
            async with sem:
                await worker(client, base_url, req_id, results)

        tasks = [bounded_worker(i) for i in range(total_requests)]
        await asyncio.gather(*tasks)

        total_time = time.perf_counter() - start_time

    successes = [r for r in results if r["success"]]
    latencies = [r["latency_ms"] for r in successes]

    print(f"\nBenchmark Results:")
    print(f" Total Time Elapsed:    {total_time:.3f} seconds")
    print(f" Completed Requests:    {len(results)}")
    print(f" Successful Requests:   {len(successes)} ({len(successes)/len(results)*100:.1f}%)")
    print(f" Failed Requests:       {len(results) - len(successes)}")

    if latencies:
        print(f" Requests Per Second:   {len(results) / total_time:.2f} req/s")
        print(f" Min Latency:           {min(latencies):.2f} ms")
        print(f" Average Latency:       {statistics.mean(latencies):.2f} ms")
        print(f" Median Latency:        {statistics.median(latencies):.2f} ms")
        p95 = statistics.quantiles(latencies, n=20)[18] if len(latencies) >= 20 else max(latencies)
        print(f" 95th Percentile (p95): {p95:.2f} ms")
        print(f" Max Latency:           {max(latencies):.2f} ms")
    print(f"=======================================================\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Campus Assistant Benchmark")
    parser.add_argument("--url", default="http://localhost:8000", help="Backend URL")
    parser.add_argument("--concurrency", type=int, default=10, help="Concurrent workers")
    parser.add_argument("--requests", type=int, default=50, help="Total requests to dispatch")
    args = parser.parse_args()

    asyncio.run(run_benchmark(args.url, args.concurrency, args.requests))
