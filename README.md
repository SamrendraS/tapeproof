# Tapeproof

[Open the Solana desk](https://samrendras.github.io/tapeproof/) · [Watch the 54-second demo](https://samrendras.github.io/tapeproof/demo.mp4) · [Subscribe to the RSS feed](https://samrendras.github.io/tapeproof/feed.xml) · [Request an integration](https://github.com/SamrendraS/tapeproof/issues/new?template=desk.yml)

Before you write that buyers rushed into a token, check how much of the buying came from a handful of addresses.

In the **15 December 2026, 09:29 UTC** scan, the latest 300 snowball/SOL swaps on PumpSwap showed **$2,281 of net buying**. Remove the largest sender by traded USD and $1,351 of buying remains. Remove the top three and the other 118 addresses show **$1,315 of net selling**. The 200-swap window agrees. The last 100 swaps point the other way.

That distinction changes the story. A writer can report what a few addresses did without claiming to know how many people bought, why they traded or what happens next.

![The working report at the three-address cutoff](docs/overview.jpg)

## Try the exact example

The saved sample contains aggregate results from 6,000 swaps in 20 trending pools. Reproduce it without network access, keys, a wallet or a package install. Use Python 3.9 or newer.

```sh
python3 -B -m unittest discover -s tests -v
python3 -B publish.py
python3 -m http.server 8000 --bind 127.0.0.1 --directory site
```

Open [localhost](http://127.0.0.1:8000/). Select snowball/SOL and change **Exclude top** from 1 to 3. Compare the 100, 200 and 300 swap windows. **Save chart** generates a PNG locally. **Copy brief** includes the sample period, source links and qualifications. Saved pools stay in the browser.

For a new scan, run `python3 -B publish.py --live`. It queries the two providers serially, takes a few minutes and writes a static site. The optional `CG_DEMO_KEY` environment variable goes only to CoinGecko. The scanner reads the process environment, not an .env file. No paid key is required for the included example. Public API limits and availability can vary.

## How CoinGecko API is used

The scanner requests [SOL/USD market history](https://docs.coingecko.com/reference/coins-id-market-chart) from CoinGecko once per run. It compares the median token price in the first ten swaps with the median in the last ten. At the median time of each group, it selects the most recent SOL quote at or before that time. Both quotes must be at most ten minutes old, distinct, and the swap midpoints must be at least ten minutes apart.

Relative return is the token price ratio divided by the SOL price ratio, less one. The sample token gained 9.1% in USD, while SOL gained 1.5%. Measured against SOL, the token gained 7.5%. These ratios use unrounded inputs. **Best vs SOL** ranks pools by this calculation. Windows can cover different periods, so the ranking is exploratory. The publisher rejects a scan with no usable reference prices.

[Data provided by CoinGecko](https://www.coingecko.com/en/api) and [GeckoTerminal](https://www.geckoterminal.com/solana). The public demo is free. A commercial installation needs data rights appropriate to its use.

## How Solana is used

GeckoTerminal supplies the trending Solana pools and up to 300 recent swaps per pool over the past 24 hours. The scanner checks the base mint, side, timestamp, sender, USD volume, price, provider anomaly flag and trade ID. It requires at least 30 accepted swaps, 11 sender addresses and a latest swap within the past hour. Pools link to GeckoTerminal and tokens to Solscan. A routed trade can appear across pools. Counts refer to swaps, not distinct transactions or people.

The scanner groups swaps by sender, ranks senders by purchases plus sales and computes net USD purchases after removing the largest 1, 3, 5 or 10 senders. It discards individual sender addresses and transaction data before publication. A sender might be a router, and a person may use several addresses. The analysis says nothing about intent, ownership or how prices would have evolved under different trading.

## How a lead earns an alert

1. A reversal counts as material if both net amounts have opposite signs and magnitudes of at least $25 and 2% of the original sample volume. These are editorial thresholds.
2. Re-rank inside the latest 100, 200 and full set of swaps where available. The windows overlap. They are not independent replications.
3. Remove each consecutive group of ten swaps in turn and recompute rankings. The RSS feed requires a material top-three reversal in the same direction across at least two windows and 90% of these removal tests.
4. For top-three reversals, shuffle sender labels 499 times while preserving trade amounts, sides and each sender’s swap count. Count equally large or larger opposite residuals. This comparison helps identify the effect of a few big trades. It is descriptive and does not establish statistical significance.

In the included sample eight pools changed sign. Four cleared the size threshold. One qualified for RSS. The feed suppresses overlapping alerts for the same pool and direction. When a newer sample from the same pool no longer qualifies, the feed publishes a follow-up. Missing data alone never triggers a reversal notice. The app links the earlier and later readings and flags overlap. The default list favours reversals that persist across checks and have a usable SOL comparison. It is a list of reporting leads, not an investment ranking.

![Window checks and matched SOL comparison](docs/proof.jpg)

## A real follow-up

The next cloud scan at 09:44 UTC on 15 December returned $6,161 of net buying and $2,583 of net buying after the same exclusion. The reversal had disappeared. The windows overlap, so the two readings cannot be treated as independent observations. [Original scan](https://samrendras.github.io/tapeproof/#1797326950/4KfHWqcSJWsrTq19FLzFYm3cGN4oASAj7ZCiUoFx16KS/3) · [Follow-up](https://samrendras.github.io/tapeproof/#1797327894/4KfHWqcSJWsrTq19FLzFYm3cGN4oASAj7ZCiUoFx16KS/3)

## Publishing and retention

GitHub Actions runs at minute 17 of each hour, subject to runner availability. Each run tests the code, retrieves the earlier report archive, scans both sources, builds the RSS feed and deploys the static files. It stops on insufficient coverage, stale benchmarks or archive errors so the last successful deployment remains available. Inspect [the timestamps](https://samrendras.github.io/tapeproof/status.json) or [the workflow](https://github.com/SamrendraS/tapeproof/actions/workflows/pages.yml).

Each evidence link fixes the scan time, pool address and cutoff. The site retains seven days of reports, capped at 200 editions. Use the PNG for a permanent record. The original sample remains reproducible from this repo. No newsletter signup, tracking pixel, wallet signing or automated social posting is involved.

Built on 15 December 2026. Code, tests and demo were produced with AI assistance. The demo uses a real scan. For a private deployment with your own licensed feed, [describe the use case without posting private data](https://github.com/SamrendraS/tapeproof/issues/new?template=desk.yml).
