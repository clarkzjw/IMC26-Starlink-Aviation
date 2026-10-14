# IMC '26: Measuring Starlink Aviation Around the World

This repository contains artifacts associated with the paper ***[Measuring Starlink Aviation Around the World](https://dl.acm.org/doi/10.1145/3777912.3839781)***, published at the [2026 ACM Internet Measurement Conference (IMC '26)](https://conferences.sigcomm.org/imc/2026/).

This paper received the [**Best Student Paper Award**](https://conferences.sigcomm.org/imc/2026/awards/) at IMC '26.

## Coverage

Ookla has independently validated several of the main findings of this paper using its own `inside-out` Speedtest data. Click the image below to watch the video on LinkedIn:

[![](./static/ookla.png)](https://www.linkedin.com/posts/luke-kehoe_on-a-starlink-connected-flight-the-city-ugcPost-7519146674263498752-PqaA/)

## Citation

If you use this repository or dataset in your research, please cite our paper:

<details>
<summary>BibTeX</summary>

```bibtex
@inproceedings{zhao2026starlinkaviation,
author = {Zhao, Jinwei and Pan, Jianping},
title = {Measuring Starlink Aviation Around the World},
year = {2026},
isbn = {9798400723278},
publisher = {Association for Computing Machinery},
address = {New York, NY, USA},
url = {https://doi.org/10.1145/3777912.3839781},
doi = {10.1145/3777912.3839781},
booktitle = {Proceedings of the 2026 ACM Internet Measurement Conference},
pages = {1118–1132},
numpages = {15},
keywords = {LEO, starlink, aviation, in-flight connectivity, MPLS},
location = {Karlsruhe Institute of Technology, Karlsruhe, Germany},
series = {IMC '26}
}
```

</details>

## Starlink MPLS-to-PoP Mapping

The [mpls-label-to-pop.csv](https://github.com/clarkzjw/starlink-geoip-data/blob/master/mpls/mpls-label-to-pop.csv) file contains the SR-MPLS label-to-PoP mappings we have identified in Starlink's global backbone network. We publish this mapping in the [starlink-geoip-data](https://github.com/clarkzjw/starlink-geoip-data) repository.

## Datasets / [sample](./sample)

We do not directly release the mapping between IPv6 router addresses and aircraft tail numbers due to the potential dual-use risks associated with such information.

If you require the complete mapping between IPv6 router addresses and aircraft, time-series MPLS label/PoP changes, or `outside-in` latency measurements for specific IPv6 router addresses over a given time period, please contact Dr. Jianping Pan [`pan@uvic.ca`](mailto:pan@uvic.ca).

### Inside-out

The [`inside-out`](./sample/inside-out/) folder contains the `inside-out` measurements collected on six Starlink-equipped WestJet flights, as listed in Table 4 of the paper.

+ Flight tracks: The `flight` folder contains aircraft GPS tracks derived from ADS-B data.
+ GeoIP/traceroute: The `geoip` folder contains Cloudflare colo codes, DNS responses from Cloudflare/Google/Quad9, public IP information (IPinfo), and mtr and traceroute results from the passenger device to Cloudflare.
+ Latency/throughput: The `leoviz` folder contains `inside-out` latency measurements over Wi-Fi to the Starlink gateway, as well as downlink/uplink iPerf3 throughput measurements.

### Outside-in

The [`outside-in`](./sample/outside-in/) folder contains sample time series of MPLS label changes for selected aircraft, and the [20260820-QR720](./sample/outside-in/20260820-QR720/) folder contains both the `inside-out` and `outside-in` measurements from Qatar Airways QR720 (Seattle-Doha) on August 20, 2026.

At the time of the measurement, our VPS provider in Sofia (OVHcloud) experienced routing issues to the Starlink Sofia PoP, resulting in abnormally high latency. As a result, the `outside-in` latency measurements exclude the segment during which the aircraft was associated with the Sofia PoP.

### Setup

To download the data in the `sample` directory, first install [`uv`](https://github.com/astral-sh/uv) for your operating system.

Then set up the environment:

```bash
uv sync
```

The data is managed by [`DVC`](https://doc.dvc.org/start) and is stored in a public Cloudflare R2 bucket:

```bash
uv run dvc pull
```

Once completed, the output should look similar to the following:

```
...
Applying changes |22.7k [00:15, 1.43kfile/s]
A       sample/inside-out/
A       sample/outside-in/20260820-QR720/inside-out/
A       sample/outside-in/20260820-QR720/outside-in/
7506 files fetched and 22658 files added
```

## License

The public data in this repository is licensed under [CC-BY-SA 4.0](https://github.com/clarkzjw/starlink-geoip-data/blob/master/LICENSE). Please cite our paper if you use this dataset in your research.
