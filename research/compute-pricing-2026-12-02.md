# Compute pricing research: Beam Cloud, AWS and the alternatives

Status: Historical. A dated record of list prices read on 1 and 2 December 2026. Prices move, so re-read a provider's page before relying on a figure.

## What this file holds

- **Part 1** is the finished report, exported on 2 December 2026 from the live document "On-demand vs cheapest compute: price comparison" (https://claude.ai/artifact/L9EHdDmtbjFHxjXMmnGe6u). The report's one chart does not export. Its data is in Part 2, section I.
- **Part 2** is the data behind the report, arranged by subject: method and what could not be verified, Beam's full price data, the AWS tables, every other price list collected, the API stability evidence and the chart data.
- **Part 3** is the research notes as they came back, 16 of them, with their quotes and source links. They are unedited. Where a note disagrees with Part 1 or Part 2, the earlier part is the checked version.

## The questions asked, in order

1. Compare on-demand compute with the cheapest compute, AWS-style, using AWS pricing and the Beam Cloud price list, and check the other competitors on the web.
2. Name a proper provider with stable APIs and the cheapest pricing.
3. Add the on-demand compute alternatives to that pick, not only VMs.
4. Show unit prices (per vCPU, per GiB of memory, per GPU) and memory-heavy machines, not only one CPU-heavy size.

## Short answers

- **Beam's list is its on-demand Performance tier:** $0.05 per vCPU-hour plus $0.01 per GiB-hour. That is 1.2 to 2.1 times AWS On-Demand for a comparable x86 machine. Beam also sells Shared ($0.011 and $0.0055) and Spot ($0.0063 and $0.00135).
- **Unit prices:** AWS EC2 works out to about $0.0315 per vCPU-hour and $0.0031 per GiB-hour, Oracle E4 to $0.0125 and $0.0015. Beam's premium is largest on memory.
- **Pick for on-demand containers and VMs:** Oracle Cloud. Container Instances cost $0.062 an hour and an E5 Flex VM $0.076 for 4 vCPU with 8 GB, both stop billing when stopped, and Oracle puts 12 months of API change notice in writing. AWS Fargate ($0.198) is the safer default and Fargate Spot ($0.063) matches Oracle for interruptible work.
- **Pick for a machine that never stops:** Vultr at $40 a month or DigitalOcean at $48.
- **GPUs:** Lambda ($3.79 per H100-hour) has the steadiest API of the specialists. Runpod ($2.89) replaced its API in 2026. Hyperstack ($2.70), DigitalOcean ($4.41) and Nebius ($4.50) publish an SLA.
- **Could not be ordered on 1 December 2026:** Hetzner's CX and CAX plans (closed to new orders since 26 June 2026) and OVHcloud's $7.60 VPS-1 (out of stock in both US datacentres).

## Conventions

- US dollars unless marked. Euro prices are not converted and exclude VAT.
- AWS is US East (N. Virginia), Azure is East US, Google is us-central1. Linux, shared tenancy.
- A month is 730 hours unless a provider's own monthly price is quoted.
- "GB" and "GiB" follow each provider's own wording.
- "Not verified" means the provider's page could not be read and nothing was filled in from memory.

## Contents

- **Part 1: the report**
  - Which provider to pick
  - On demand against cheapest, size by size
  - Unit prices: per vCPU, per GiB of memory, per GPU
  - How many hours before a flat price wins
  - Beam Cloud: the three tiers behind the list
  - Other on-demand platforms
  - Cheapest always-on VMs
  - GPUs
  - CI/CD runners
  - Storage and egress
  - Sources
- **Part 2: raw data and evidence**
  - A. Method
  - B. Beam Cloud
  - C. AWS, US East (N. Virginia), Linux
  - D. On-demand platforms: rates as published
  - E. VM providers
  - F. GPU price lists
  - G. CI/CD runners
  - H. API stability evidence
  - I. Chart data
  - J. Working notes
- **Part 3: research notes as returned**
  - N1. Beam pricing page
  - N2. Beam home page and tiers
  - N3. Sandbox platforms
  - N4. CI runners
  - N5. App platforms
  - N6. AWS billing rules
  - N7. GPU rental clouds
  - N8. Serverless and hyperscaler GPUs
  - N9. VM clouds
  - N10. What AWS counts as a vCPU
  - N11. API stability of usage-billed platforms
  - N12. API stability of VM clouds
  - N13. Independent on-demand platforms
  - N14. Hyperscaler on-demand products
  - N15. GPU provider stability
  - N16. Unit prices: memory-heavy VMs and GPUs

# Part 1: the report

**On-demand vs cheapest compute: price comparison.** Dated 1 December 2026, last edited 2 December 2026. Exported at revision 54.

Beam Cloud's listed prices are its on-demand Performance tier: $0.05 per vCPU-hour plus $0.01 per GiB-hour. That is 1.2 to 2.1 times the AWS On-Demand price of a comparable x86 machine, and 1.8 to 2.3 times the Graviton price. AWS itself works out to about $0.03 per vCPU-hour and $0.003 per GiB-hour, so Beam's premium is largest on memory.

Beam's Spot tier costs 87% less than its on-demand rate. A 4 vCPU · 8 GiB machine is $0.036 an hour there, against $0.039 to $0.047 for the cheapest AWS Spot instances of that size. Among established providers with stable APIs, Oracle Cloud is the cheapest on demand, at $0.062 an hour for a container and $0.076 for a VM, and Vultr is the cheapest flat plan at $40 a month.

Beam's H100 at $3.44 an hour is half the AWS On-Demand price of $6.88, and specialist GPU clouds start near $2.

## Which provider to pick

Oracle Cloud is the cheapest established provider with a stable API, both on demand and for a machine you stop yourself. Its Container Instances run 4 vCPU and 8 GB for $0.062 an hour and its E5 Flex VM for $0.076, and both stop billing when stopped. AWS Fargate is the safer on-demand default at $0.198 an hour. For a machine that never stops, a flat plan is cheaper: Vultr at $40 a month or DigitalOcean at $48.

### On demand, billed by the second

For containers started and stopped by API, Oracle Container Instances are the cheapest from an established provider. AWS Fargate has the longest record, and Fargate Spot matches Oracle's price for work that can be interrupted.

Prices are per hour of running time. The month column is a 4 vCPU · 8 GB container that runs 8 hours a day.

| Product | 2 vCPU · 8 GB | 4 vCPU · 8 GB | Month at 8 hours a day | When idle or stopped | Record and API | SLA | Catch |
| --- | --- | --- | --- | --- | --- | --- | --- |
| **[Oracle Container Instances](https://docs.oracle.com/en-us/iaas/Content/container-instances/overview-of-container-instances.htm)**, E4 | $0.037 | $0.062 | $15 | Stopping pauses billing | Since December 2022. 12 months of written notice before an API change | Not confirmed: the page refused automated reading | 15 GB of local disk. New accounts start at 6 OCPUs. The Arm A1 shape is $0.052 |
| [AWS Fargate](https://aws.amazon.com/fargate/pricing/) | $0.117 | $0.198 | $48 | Billed only while a task runs, one-minute minimum | Since 2017. 12 months of notice in the [AWS agreement](https://aws.amazon.com/agreement/) | [99.99%](https://aws.amazon.com/ecs/sla/) across zones, 99.5% per task | New accounts start at 6 vCPUs |
| AWS Fargate Spot | $0.037 | $0.063 | $15 | Same | Since 2019 | Same | Interrupted with 2 minutes of notice |
| [Azure Container Instances](https://azure.microsoft.com/en-us/pricing/details/container-instances/) | $0.117 | $0.198 | $48 | Billing stops with the group, and its state is lost | Since 2018. API versions are kept [at least 3 years](https://learn.microsoft.com/en-us/azure/developer/intro/azure-service-sdk-tool-versioning) | 99.9% | The Spot variant, $0.059, is still in preview |
| [Google Cloud Run](https://docs.cloud.google.com/run/cud) | $0.187 | $0.317 | $77 | Request-based services bill nothing while idle | Since 2019. 12 months of notice in [Google's terms](https://cloud.google.com/terms) | 99.95% | Up to 8 vCPU and 32 GiB. Request-based billing is a third higher |
| [Azure Container Apps](https://learn.microsoft.com/en-us/azure/container-apps/billing) | $0.216 (4 GiB) | $0.432 | $105 | Scaled to zero costs nothing | API versions are kept at least 3 years | 99.95% | Up to 4 vCPU and 8 GiB, with memory fixed at 2 GiB per vCPU |
| [Cloudflare Containers](https://developers.cloudflare.com/containers/pricing/) | $0.216 | $0.360 | $87 | Nothing while asleep, and the disk is wiped | Generally available since April 2026. No minimum notice in its API policy | Not named in Cloudflare's SLA | CPU billed only when used. Up to 4 vCPU and 12 GiB |
| [AWS Lambda](https://aws.amazon.com/lambda/pricing/) | $0.480 | $0.480 | $117 | Idle is free | Since 2015. Runtimes get 180 days of notice | [99.95%](https://aws.amazon.com/lambda/sla/) | 30 minutes per run at most |

Sandboxes that pause and resume are newer at the established providers. Prices are for 2 vCPU and 4 GiB, the size most of them share.

| Sandbox | Per hour | When paused | Status |
| --- | --- | --- | --- |
| [DigitalOcean MicroVMs](https://docs.digitalocean.com/products/microvms/details/pricing/) | $0.078 | Storage only. Memory and processes are kept | Generally available since 17 November 2026. One region, no SLA |
| [E2B](https://e2b.dev/pricing) | $0.166 | Not billed | The specialist. Several breaking changes in 2026 |
| [Cloudflare Sandbox](https://developers.cloudflare.com/sandbox/) | $0.180 | Nothing, and files are deleted when it stops | Generally available since April 2026 |
| [Azure Container Apps Sandboxes](https://learn.microsoft.com/en-us/azure/container-apps/sandboxes-overview) | $0.216 | Storage only. Memory and disk are kept | Status not stated on Microsoft's page |
| [AWS Lambda MicroVMs](https://docs.aws.amazon.com/lambda/latest/dg/microvms-launching.html) | $0.297 | Snapshot storage only. Memory and disk are kept | Since June 2026. 8-hour lifetime |
| [Vercel Sandbox](https://vercel.com/docs/vercel-sandbox/pricing) | $0.341 | Snapshot storage only. Files are kept | Generally available since January 2026. Four major SDK versions in 2026 |

- Oracle's pricing and SLA pages refused automated reading. Confirm in an account that Container Instances carry no surcharge over the shape price, and what uptime Oracle commits to.
- For an HTTP service that should scale to zero by itself, Cloud Run's request-based billing charges nothing while idle.
- For sandboxes, DigitalOcean MicroVMs are the cheapest from an established company and are two weeks past launch. Its sizes jump from 2 vCPU · 4 GiB to 8 vCPU · 16 GiB.

### GPUs on demand

For a single H100, Lambda at $3.79 an hour has the steadiest API among the specialist clouds. Runpod is cheaper at $2.89 and replaced its API during 2026. The cheapest providers with a published SLA are Hyperstack at $2.70, DigitalOcean at $4.41 and Nebius at $4.50.

| Provider | H100, per GPU-hour | API, and what changed in 2026 | When stopped | SLA | Catch |
| --- | --- | --- | --- | --- | --- |
| [Hyperstack](https://www.hyperstack.cloud/gpu-pricing) | $2.70 | REST v1. [Three endpoints removed or changed](https://docs.hyperstack.cloud/docs/release-notes/) | Full price while stopped. A hibernated VM pays for disk and address only | [99.5%](https://www.hyperstack.cloud/slas) | Billed by the minute |
| [Runpod](https://www.runpod.io/pricing) Secure Cloud | $2.89 | REST v2. [v1 was retired](https://docs.runpod.io/release-notes) in November on 89 days of notice, and GraphQL goes in early 2027 | Volume storage only | Enterprise contracts only | [Two regions](https://uptime.runpod.io/) were down for about a day each in November. Also sells the RTX 4090, at $0.89 |
| [Thunder Compute](https://www.thundercompute.com/pricing) | $3.20 | REST v1. Rates can change without notice | No stop: snapshot, then delete | None | A company of about 10 people |
| **[Lambda](https://docs.lambda.com/api/cloud)** | $3.79 | REST v1. Nothing removed | No stop: terminate, and keep a filesystem | None published | First-come capacity |
| [DigitalOcean](https://www.digitalocean.com/pricing/gpu-droplets) | $4.41 | REST v2 since 2015. No endpoint removed | Full price until destroyed | [99%](https://www.digitalocean.com/sla/gpu-droplets) | 5-minute minimum |
| [Nebius](https://docs.nebius.com/compute/resources/pricing) | $4.50 | REST and gRPC, parts still alpha. A CLI command group was [removed](https://docs.nebius.com/changelog) on a week of notice | Disks only | [99.5%](https://docs.nebius.com/legal/sla-levels/compute) | The single-H100 size is offered in one EU region |
| [AWS](https://aws.amazon.com/ec2/pricing/on-demand/) p5.4xlarge | $6.88 | Version unchanged since 2016 | Disk only | 99.99% per region | Spot $4.67, 3-year reserved $2.97 |
| [Azure](https://prices.azure.com/api/retail/prices) NC40ads H100 v5 | $6.98 | API versions kept at least 3 years | Disk only, once deallocated | Not checked | Spot $1.56, 3-year reservation $3.84 |

- Crusoe, Together AI and CoreWeave sell H100s only in machines of 8. Crusoe is the one specialist with a written notice period, 90 days.
- For the RTX 4090, Runpod is the only established cloud with a public API that lists it: $0.89 on Secure Cloud and $0.34 on Community Cloud. The marketplaces start lower, Vast.ai at $0.38, TensorDock at $0.35 and Salad at $0.16, and none has an SLA.
- If the work can be interrupted, Azure Spot at $1.56 is the cheapest H100 from an established provider.
- Live stock was not tested at any GPU provider, because that needs an account.

### Always on, or a VM you stop yourself

Monthly figures are for a 4 vCPU · 8 GB machine at 730 hours and at 243 hours (8 hours a day), with the disk and address charges each provider lists.

| Provider | Price | Month, always on | Month, 8 hours a day | API | SLA | Catch |
| --- | --- | --- | --- | --- | --- | --- |
| **[Oracle Cloud](https://apexapps.oracle.com/pls/apex/cetools/api/v1/products/?currencyCode=USD)** E5 Flex | $0.076 an hour | $58 | $21 | Version 20160918, with a written [12 months of notice](https://docs.oracle.com/en-us/iaas/Content/API/Concepts/usingapi.htm) before an API is removed or changed | Not confirmed: the page refused automated reading | New accounts start at 6 OCPUs (12 vCPU) per availability domain |
| Oracle Cloud A1 Flex (Arm) | $0.052 an hour | $40 | $15 | Same | Same | Arm only. Oracle says A1 capacity may be limited |
| [Vultr](https://api.vultr.com/v2/plans) | $40 a month | $40 | $40 | v2, [generally available since 2021](https://blogs.vultr.com/API-v2-Has-Reached-General-Availability). No API change logged in 12 months. No written notice period | Not confirmed: the page refused automated reading | [Billed while stopped](https://docs.vultr.com/support/platform/billing/are-stopped-instances-still-billed-on-vultr). Private company |
| [DigitalOcean](https://www.digitalocean.com/pricing/droplets) | $48 a month | $48 | $48 | v2, out of beta since 2015. No endpoint removed in 12 months. [1 to 6 months of notice](https://docs.digitalocean.com/platform/product-lifecycle/) | [99.99%](https://www.digitalocean.com/sla/cpu-droplets) per Droplet, 100% credit | Billed while powered off |
| [Akamai (Linode)](https://www.akamai.com/cloud/pricing) | $48 a month | $48 | $48 | v4. No written notice period | [99.99%](https://www.akamai.com/legal/sla-compute) | Billed while powered off |
| [AWS EC2](https://aws.amazon.com/ec2/pricing/on-demand/) c6a.xlarge | $0.153 an hour | $119 | $42 | [Version 2016-11-15](https://docs.aws.amazon.com/ec2/latest/devguide/Query-Requests.html), unchanged | [99.99%](https://aws.amazon.com/compute/sla/) per region | Twice the Oracle price. Spot is $0.047 an hour with 2 minutes of notice |
| [OVHcloud](https://us.ovhcloud.com/legal/sla/public-cloud/) Public Cloud d2-8 | $0.0461 an hour, or $25.53 a month | $28 | $13 if shelved when idle | OVH API v1 and OpenStack. Routes are removed with 3 to 6 months of notice | 99.95% | About 25 host incidents in its US East region in 90 days, one lasting 93 hours. Two price rises in 2026 |

- Oracle is the only provider checked that puts a 12-month notice period in writing, and its compute API version has not changed. Its SDK and command-line tool did ship breaking renames in 2026, so pin their versions.
- A [stopped Oracle instance](https://docs.oracle.com/en-us/iaas/Content/Compute/Tasks/resource-billing-stopped-instances.htm) pays only for its boot volume, $2.13 a month for 50 GB. Vultr, DigitalOcean and Akamai charge the full price while a server is off.
- Oracle includes 10 TB of egress a month. AWS charges $0.09 per GB after 100 GB.
- Oracle's preemptible instances cost half, $0.038 an hour, which is close to Beam Spot at $0.036. They cannot be stopped and restarted.
- Two things need an account to confirm before committing: that the E5 shape has capacity in your region, and Oracle's uptime SLA. The [default limit](https://docs.oracle.com/en-us/iaas/Content/General/Concepts/servicelimits.htm) of 6 OCPUs can be raised on request.

Not picked, with the deciding fact:

- [Hetzner](https://status.hetzner.com/incident/0a75c7ae-3377-41dc-aabe-601063724d24): the €8.99 CX33 has been closed to new orders since 26 June 2026 under a capacity restriction with no end date. Its API also [removed four fields or endpoints](https://docs.hetzner.cloud/changelog) in 2026.
- OVHcloud VPS: the $7.60 plan is [out of stock](https://api.us.ovhcloud.com/1.0/vps/order/rule/datacenter?ovhSubsidiary=US&planCode=vps-2025-model1) in both US datacentres, and cancelling a VPS needs a token sent by email.
- [Scaleway](https://www.scaleway.com/en/virtual-instances/sla/): no SLA on its DEV1 and PLAY2 plans.
- [Beam](https://www.ycombinator.com/companies/beam): a team of 5, an SDK still at version 0.2, [no REST route for VMs](https://docs.beam.cloud/v2/reference/platform-api) and no SLA.
- [Fly.io](https://fly.io/legal/sla-uptime/): an SLA only on the Enterprise plan from $2,500 a month, a [Terraform provider archived](https://github.com/fly-apps/terraform-provider-fly) in 2024, and GPUs retired in 2026. Suspend is limited to machines of 2 GB.
- [Koyeb](https://www.koyeb.com/blog/koyeb-is-joining-mistral-ai-to-build-the-future-of-ai-infrastructure): agreed in February 2026 to be bought by Mistral AI, and its [scale-to-zero](https://www.koyeb.com/docs/run-and-scale/scale-to-zero) is still in public preview.
- [Northflank](https://northflank.com/blog/incident-report-october-30-security-incident): an attacker ran code through its API on 30 October 2026 and took secrets from 1.5% of teams.
- [Railway](https://blog.railway.com/p/incident-report-october-security-incident): an attacker decrypted customer variables in up to 1.85% of workspaces in October 2026, and its status page lists 49 incidents in 90 days.
- [Modal](https://modal.com/docs/sdk/py/changelog), [E2B](https://docs.e2b.dev/changelog) and [Daytona](https://status.app.daytona.io/incident/1140889): SDK-first, with breaking releases every few months. Daytona also reported a host breach on 28 November 2026.
- [Render](https://render.com/docs/sandboxes): its services are always on, and its sandboxes are in public beta.

## On demand against cheapest, size by size

On demand, Beam costs 1.2 to 2.1 times what AWS charges for a comparable x86 instance. Beam's Spot tier is 5 to 35% cheaper than the cheapest AWS Spot instance with dedicated vCPUs.

Prices are US dollars per hour of running time. Beam figures are from its [pricing page](https://www.beam.cloud/pricing). AWS figures are Linux in US East (N. Virginia), read from the [AWS price list](https://aws.amazon.com/ec2/pricing/on-demand/) and the [Spot price feed](https://aws.amazon.com/ec2/spot/pricing/) on 1 December 2026.

| Price per hour | 1 vCPU · 1 GiB | 2 vCPU · 2 GiB | 2 vCPU · 4 GiB | 2 vCPU · 8 GiB | 4 vCPU · 8 GiB |
| --- | --- | --- | --- | --- | --- |
| Beam product at this size | Function, Smallest VM | Endpoint | Task Queue worker | Sandbox | Virtual Machine, CI/CD Runner |
| **Beam Performance** (on demand, no CPU sharing) | $0.0600 | $0.1200 | $0.1400 | $0.1800 | $0.2800 |
| Beam Shared (shared vCPUs, not interrupted) | $0.0165 | $0.0330 | $0.0440 | $0.0660 | $0.0880 |
| Beam Spot (can be interrupted) | $0.0077 | $0.0153 | $0.0180 | $0.0234 | $0.0360 |
| **AWS On-Demand**, dedicated vCPU, x86 | $0.0513 | $0.0765 | $0.0765 | $0.0864 | $0.1530 |
| AWS On-Demand, dedicated vCPU, Graviton (Arm) | $0.0340 | $0.0680 | $0.0680 | $0.0770 | $0.1360 |
| AWS On-Demand, burstable (t4g) | $0.0084 | $0.0168 | $0.0336 | $0.0672 | $0.1344 |
| AWS 1-year reserved, dedicated x86 | $0.0340 | $0.0506 | $0.0506 | $0.0572 | $0.1012 |
| AWS 3-year reserved, dedicated x86 | $0.0226 | $0.0337 | $0.0337 | $0.0392 | $0.0674 |
| AWS Spot, cheapest with dedicated vCPUs | $0.0082 | $0.0235 | $0.0235 | $0.0247 | $0.0474 |
| AWS Spot, cheapest burstable | $0.0022 | $0.0051 | $0.0126 | $0.0224 | $0.0387 |

- **On demand.** Beam Performance is 1.2 times AWS x86 at the smallest size and 1.6 to 2.1 times at the others. Against Graviton it is 1.8 to 2.3 times.
- **Shared CPU.** Beam Shared costs about twice AWS's burstable t4g at the two smallest sizes and 31% more at 2 vCPU · 4 GiB. It costs about the same at 2 vCPU · 8 GiB and 35% less at 4 vCPU · 8 GiB, where the AWS instance has 16 GiB. AWS burstable instances sustain only 10 to 40% of each vCPU before extra charges, and Beam does not say how its Shared vCPUs are shared.
- **Cheapest.** Beam Spot is 87% below Beam's own on-demand price at every size. The cheapest AWS Spot instance with dedicated vCPUs was 69 to 84% below the x86 On-Demand price. AWS's burstable Spot instances are cheaper than Beam Spot at every size except 4 vCPU · 8 GiB. Beam Spot gives 30 seconds of notice before an interruption and AWS gives two minutes.
- **A full month.** A 4 vCPU · 8 GiB machine running all 730 hours costs $204 on Beam Performance, $112 on AWS On-Demand, $64 on Beam Shared, $49 on a 3-year AWS reservation, $35 on AWS Spot and $26 on Beam Spot.

AWS instances behind each row, left to right:

- Dedicated x86: c7a.medium (1 vCPU, 2 GiB), c6a.large (2 vCPU, 4 GiB) for both of the next two columns, m6a.large, c6a.xlarge. AWS sells no 1 vCPU · 1 GiB or 2 vCPU · 2 GiB instance with dedicated vCPUs, so those columns use the next size up.
- Graviton: c6g.medium, c6g.large, c6g.large, m6g.large, c6g.xlarge.
- Burstable: t4g.micro (2 vCPU), t4g.small, t4g.medium, t4g.large, t4g.xlarge (16 GiB). The x86 t3a sizes cost 12% more.
- Reserved: the same dedicated x86 instances, standard class, no upfront payment. A reservation is charged for every hour of its term, whether the instance runs or not.
- Spot, dedicated: c6gd.medium (Arm), c5.large, c5.large, r6in.large (16 GiB), m5.xlarge (16 GiB). Spot, burstable: t9g.micro (Arm), t3a.small, t3a.medium, t3.large, t3.xlarge (16 GiB). These were the cheapest in the feed that day, and Spot prices move.

Beam's pricing page names VMs, sandboxes and CPU functions for the Shared and Spot tiers. It does not say whether endpoints and task queues can use them.

A Beam vCPU is one thread, since Beam counts 2 physical cores as 4 vCPU. AWS's c6a and m6a instances count the same way. On Graviton and c7a a vCPU is a whole core, by AWS's [CPU options table](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/cpu-options-supported-instances-values.html).

AWS bills three things on top that Beam's list does not: the disk, a public IPv4 address and data sent to the internet. They are priced under Storage and egress below.

## Unit prices: per vCPU, per GiB of memory, per GPU

Memory is where the prices differ most. A GiB of memory costs $0.0015 an hour at Oracle, about $0.003 on AWS EC2, $0.0044 on Fargate and $0.01 on Beam's on-demand tier. A vCPU costs $0.0125 at Oracle, about $0.03 on AWS and $0.05 on Beam.

### What a vCPU and a GiB of memory cost

Rates are per hour, sorted by the memory rate. AWS, Azure and Google sell fixed machine sizes, so their rates are worked out from the price steps between their compute, general and memory families.

| Provider and product | Per vCPU-hour | Per GiB-hour | Memory limits and basis |
| --- | --- | --- | --- |
| Azure Container Instances Spot | $0.0122 | $0.0013 | Preview |
| Beam Spot | $0.0063 | $0.00135 | Interruptible |
| AWS Fargate Spot | $0.0129 | $0.0014 | Up to 8 GB per vCPU |
| AWS EC2, 3-year reserved | $0.0138 | $0.0015 | Worked out from c6a, m6a and r6a |
| Oracle E4 Flex, VM or Container Instance | $0.0125 | $0.0015 | Memory is set separately from the vCPU count |
| Oracle A1 Flex (Arm) | $0.0100 | $0.0015 |  |
| Oracle E5 Flex | $0.0150 | $0.0020 |  |
| AWS EC2 On-Demand, Graviton | $0.0281 | $0.0028 | Worked out from c6g, m6g and r6g |
| Google Compute Engine E2 | $0.0218 | $0.0029 | Worked out from a third-party price list |
| **AWS EC2 On-Demand, x86** | $0.0315 | $0.0031 | Worked out from c6a, m6a and r6a. Each family fixes memory at 2, 4 or 8 GiB per vCPU |
| Azure VMs | $0.0313 | $0.0035 | Worked out from D2as v6 and E2as v6 |
| Google Compute Engine N4 | $0.0312 | $0.0035 | Worked out from a third-party price list |
| AWS Fargate | $0.0405 | $0.0044 | Up to 8 GB per vCPU |
| Azure Container Instances | $0.0405 | $0.0045 |  |
| Beam Shared | $0.0110 | $0.0055 | Up to 16 GiB per machine |
| Google Cloud Run | $0.0648 | $0.0072 | Up to 32 GiB |
| Modal functions | $0.0236 | $0.0080 | Preemptible |
| Northflank | $0.0167 | $0.0083 |  |
| Fly.io performance | $0.0458, with 2 GB included | $0.0083 for extra memory | Up to 128 GB |
| DigitalOcean MicroVMs | $0.0220 | $0.0085 | Fixed at 2 GiB per vCPU |
| Cloudflare Containers | $0.0720, when used | $0.0090 | Up to 12 GiB |
| **Beam Performance** | $0.0500 | $0.0100 | The on-demand list price |
| Azure Container Apps | $0.0864 | $0.0108 | Fixed at 2 GiB per vCPU |
| Railway | $0.0278 | $0.0139 | Billed on use |
| AWS Lambda MicroVMs | $0.1176 | $0.0156 | Fixed at 2 GB per vCPU |
| E2B and Daytona | $0.0504 | $0.0162 | Up to 8 GiB |
| Vercel Sandbox | $0.1280, when used | $0.0212 | Fixed at 2 GB per vCPU |
| Modal sandboxes | $0.0710 | $0.0240 |  |
| Runloop | $0.1080 | $0.0252 |  |
| AWS Lambda | Included with memory | $0.0600 | Up to 10 GB, with one vCPU per 1.77 GB |

- Beam Performance charges 1.6 times AWS for a vCPU and 3.2 times for a GiB of memory. Against Oracle E4 it is 4 times and 6.7 times.
- Beam's cheaper tiers split differently. Shared is cheap on CPU and dearer than AWS on memory. Spot is near the bottom on both.
- Most sandbox products fix memory at 2 GiB per vCPU or cap it at 8 to 12 GiB, so memory cannot be bought on its own there.

### A memory-heavy machine: 2 vCPU with 16 GiB

The tables above this section price CPU-heavy machines. This one prices a machine with 8 GiB per vCPU.

| Provider and product | Per hour | Month, always on | Cheaper option | Notes |
| --- | --- | --- | --- | --- |
| Beam Spot | $0.034 | $25 |  | Interruptible |
| Oracle A1 Flex | $0.044 | $32 | Preemptible at half | Arm |
| Azure Container Instances Spot | $0.046 | $33 |  | Preview |
| Oracle E4 Flex | $0.049 | $36 | Preemptible at half |  |
| AWS Fargate Spot | $0.049 | $35 |  | Interruptible |
| Oracle E5 Flex | $0.062 | $45 | Preemptible at half |  |
| Google e2-highmem-2 | $0.090 | $66 | Spot $0.054 | From a third-party price list |
| Akamai (Linode) High Memory | $0.090 | $60 |  | 2 vCPU with 24 GB |
| Vultr VX1 memory | $0.096 | $70 |  | With a 120 GB disk |
| AWS r6g.large | $0.101 | $74 | Spot $0.033 | Arm |
| Beam Shared | $0.110 | $80 |  | Shared vCPUs |
| Vultr Optimized memory | $0.110 | $80 |  | Dedicated vCPUs, 100 GB disk |
| **AWS r6a.large** | $0.113 | $83 | Spot $0.039, 3-year reserved $0.051 |  |
| Azure E2as v6 | $0.119 | $87 | Spot $0.025 |  |
| Google n4-highmem-2 | $0.119 | $87 | Spot $0.068 | From a third-party price list |
| DigitalOcean Memory-Optimized | $0.125 | $84 |  | Dedicated vCPUs, 50 GiB disk |
| AWS Fargate | $0.152 | $111 |  |  |
| Azure Container Instances | $0.152 | $111 |  |  |
| Northflank | $0.167 | $122 |  |  |
| Modal functions | $0.175 | $128 |  | Preemptible |
| Fly.io performance-2x with 16 GB | $0.192 | $138 |  |  |
| **Beam Performance** | $0.260 | $190 |  |  |
| Railway | $0.278 | $203 |  | Billed on use |
| Modal sandboxes | $0.526 | $384 |  |  |
| Runloop | $0.619 | $452 |  |  |

- Beam Performance costs 2.3 times AWS for this machine and 5.3 times Oracle E4. For the CPU-heavy 4 vCPU · 8 GiB machine the gaps were 1.8 and 4.5 times.
- E2B, Daytona, Azure Container Apps, AWS Lambda MicroVMs, Vercel Sandbox, DigitalOcean MicroVMs, Cloudflare Containers and AWS Lambda do not sell this size.
- Hetzner has no 2 vCPU plan with 16 GB. Its CCX23 has 4 dedicated vCPUs and 16 GB for €73.49 a month.
- At 4 vCPU with 32 GiB the order holds: Oracle E4 $0.098, AWS r6a.xlarge $0.227, Beam Performance $0.52.

### What a GPU costs, per card and per GB of GPU memory

The lowest-price column leaves out community tiers, marketplaces and preemptible offers.

| GPU | GPU memory | Lowest on-demand price, per GPU-hour | Per GB of GPU memory | AWS | Beam |
| --- | --- | --- | --- | --- | --- |
| A4000 | 16 GB | $0.15 at Hyperstack | $0.009 |  | $0.17 |
| T4 | 16 GB | $0.53 at AWS and Azure | $0.033 | $0.526 |  |
| RTX 4000 Ada | 20 GB | $0.50 at Koyeb | $0.025 |  | $0.87 |
| RTX A5000 | 24 GB | $0.27 at Runpod | $0.011 |  | $1.56 |
| L4 | 24 GB | $0.69 at Runpod | $0.029 | $0.805 | $1.05 |
| RTX 4090 | 24 GB | $0.66 at Beam | $0.028 |  | $0.66 |
| A10 or A10G | 24 GB | $1.01 at AWS | $0.042 | $1.006 | $1.42 |
| RTX 5090 | 32 GB | $0.77 at Beam | $0.024 |  | $0.77 |
| RTX A6000 | 48 GB | $0.35 at Thunder Compute | $0.007 |  | $1.20 |
| L40S | 48 GB | $1.08 at Beam | $0.023 | $1.861 | $1.08 |
| A100 | 80 GB | $1.09 at Thunder Compute | $0.014 | $3.431, 8 per machine | $1.49, 8 per machine |
| H100 | 80 GB | $2.50 at Koyeb | $0.031 | $6.88 | $3.44 |
| RTX PRO 6000 | 96 GB | $1.80 at Nebius | $0.019 | $3.363 | $2.41 |
| H200 | 141 GB | $3.00 at Koyeb | $0.021 | $7.91, 8 per machine | $4.79, 8 per machine |
| B200 | 180 GB | $5.50 at Koyeb | $0.031 | $14.24, 8 per machine | $11.00, 8 per machine |

- Per GB of GPU memory the older workstation cards are cheapest. An A6000 costs $0.007 per GB-hour, against $0.031 for the cheapest H100 and $0.086 for the H100 on AWS.
- Runpod's Community Cloud is lower still, with the RTX 4090 at $0.34 and the A6000 at $0.33.
- On AWS part of a GPU instance's price is the CPU and memory bundled with it. At EC2's own rates that part is $1.30 of the $6.88 H100 instance and $0.18 of the $0.805 L4 instance.

### What comes with one H100

| Provider | Per GPU-hour | vCPU with it | Memory with it |
| --- | --- | --- | --- |
| Koyeb | $2.50 | 15 | 180 GB |
| Hyperstack | $2.70 | Up to 28 | Up to 180 GB |
| Runpod Secure Cloud | $2.89 | 16 | 188 GB |
| Thunder Compute | $3.20 | 4, more at $0.04 each | 32 to 128 GB |
| Cerebrium | $3.40 | Billed on top at $0.0236 each | Billed on top at $0.008 per GB |
| Beam | $3.44 | Included, amount not stated | Included, amount not stated |
| Lambda | $3.79 | 26 | 225 GiB |
| Modal | $3.95 | Billed on top at $0.0472 per core | Billed on top at $0.008 per GiB |
| DigitalOcean | $4.41 | 20 | 240 GiB |
| Nebius | $4.50 | 16 | 200 GB |
| AWS p5.4xlarge | $6.88 | 16 | 256 GiB |
| Google a3-highgpu-1g | $11.06 | 26 | 234 GB |

- Cerebrium and Modal price the GPU alone. With 16 vCPU and 128 GiB added, an H100 hour comes to $4.80 at Cerebrium and $5.35 at Modal.
- Beam's serverless GPUs bill attached CPU and memory at $0.19 per vCPU-hour and $0.0198 per GiB-hour. Its $0.69 RTX 4090 comes to $1.77 with 4 vCPU and 16 GiB, and to $2.64 with the 6 vCPU and 41 GB that Runpod includes for $0.89.

Sources: the AWS price list, [Azure's retail price API](https://prices.azure.com/api/retail/prices), [Oracle's price list API](https://apexapps.oracle.com/pls/apex/cetools/api/v1/products/?currencyCode=USD), the [Vultr](https://api.vultr.com/v2/plans) and [Akamai](https://api.linode.com/v4/linode/types) plan APIs, [DigitalOcean](https://www.digitalocean.com/pricing/droplets), [gcloud-compute.com](https://gcloud-compute.com/) for Google, [Fly.io](https://fly.io/docs/about/pricing/), [Hetzner](https://www.hetzner.com/cloud/general-purpose), and the GPU price pages of [Runpod](https://www.runpod.io/pricing), [Lambda](https://lambda.ai/pricing), [Hyperstack](https://www.hyperstack.cloud/gpu-pricing), [Nebius](https://nebius.com/prices), [Koyeb](https://www.koyeb.com/pricing), [Thunder Compute](https://www.thundercompute.com/pricing) and [DigitalOcean](https://www.digitalocean.com/pricing/gpu-droplets), read 2 December 2026.

## How many hours before a flat price wins

Beam's on-demand rate is the cheaper buy only for a machine that is idle most of the month. Under 176 hours it beats a 3-year AWS reservation, and under 143 hours it beats a $40 flat-rate VM.

*Chart, not exported: the monthly cost of a 4 vCPU · 8 GiB machine against the hours it runs. Its data is in Part 2, section I. Chart caption: AWS and Oracle price lists, Beam pricing page and the Vultr plans API, read 1 December 2026 · compute only, 730 hours in a month.*

- The dot at 399 hours is where Beam on demand reaches the cost of an AWS On-Demand instance that nobody stops all month. The dot at 526 hours is where Oracle on demand reaches the cost of the flat Vultr plan.
- AWS On-Demand costs less than Beam Performance for every hour it runs, provided the instance is stopped when idle. AWS bills by the second too, and a stop or a start can take a few minutes.
- Oracle's line is its E5 Flex shape at $0.076 an hour, billed by the second and paused while the instance is stopped.
- The flat line is Vultr's 4 vCPU · 8 GB plan at $40 a month, the cheapest flat plan confirmed orderable that day. It crosses Beam Performance at 143 hours and Beam Shared at 455. Beam Spot never reaches it.
- The chart counts compute only. On AWS a 50 GiB disk and a public IPv4 address add $7.65 a month, and Beam's planned storage rate would add up to $3.65.

Break-even hours a month for the other sizes on the Beam list, compute only:

| Size | Beam on demand beats an AWS instance left running below | Beam on demand beats a 3-year AWS reservation below |
| --- | --- | --- |
| 1 vCPU · 1 GiB | 624 hours | 275 hours |
| 2 vCPU · 2 GiB | 465 hours | 205 hours |
| 2 vCPU · 4 GiB | 399 hours | 176 hours |
| 2 vCPU · 8 GiB | 350 hours | 159 hours |

The 2 vCPU · 4 GiB row matches the chart's 4 vCPU · 8 GiB figures because both prices are exactly double.

## Beam Cloud: the three tiers behind the list

Beam's home page shows one price per product under "Member prices", and every CPU price there is the Performance tier. Beam sells the same machines on two cheaper tiers: Shared costs 63 to 73% less and Spot costs 87% less.

| Beam rate | Per vCPU-hour | Per GiB-hour | Terms on the pricing page |
| --- | --- | --- | --- |
| Performance | $0.05 | $0.01 | No CPU sharing, not interrupted. The default for new accounts. |
| Shared | $0.011 | $0.0055 | Shared vCPUs, not interrupted, up to 8 vCPU and 16 GiB. |
| Spot | $0.0063 | $0.00135 | Spare capacity. May be interrupted with 30 seconds of notice, and an interrupted VM is restarted by hand. |
| CPU and RAM attached to a serverless GPU | $0.18972 | $0.0198 | The same on every tier, billed on top of the GPU rate. |
| Bring your own cloud | $0.019 | $0.009 | A management fee. The compute itself is billed by your own cloud account. |

- The tiers cover VMs, sandboxes and CPU-only functions, and are chosen per workload.
- Billing is by the millisecond for serverless work and sandboxes and by the second for VMs. A stopped VM has no compute charge, and starting a container is not billed.
- Beam's docs give Spot 30 seconds of notice before an interruption. A Spot VM keeps its disk and loses what was in memory. Beam publishes no interruption rate.
- Plans: Developer is $20 a month and includes $20 of credits (1 seat, 30 concurrent vCPUs, 5 GPUs). Team is $89 a month plus usage (3 seats, 1,000 vCPUs, 50 GPUs).
- Storage is not billed yet and there are no egress fees. Both are covered under Storage and egress.

Source: [Beam pricing](https://www.beam.cloud/pricing), the [Beam home page](https://www.beam.cloud/) and the Beam docs on [capacity tiers](https://docs.beam.cloud/v2/compute/capacity-tiers), read 1 December 2026.

## Other on-demand platforms

Among platforms that bill by use, Beam's on-demand rate sits mid-table. It is cheaper than E2B, Daytona and Modal's sandbox rate, and dearer than AWS Fargate and Northflank. Beam Spot is the lowest rate in the table.

Each row prices the same two machines for one hour of running time, sorted by the 4 vCPU · 8 GiB column. Every rate was read from the linked page on 1 December 2026. The rows are not like for like: some are interruptible, some share vCPUs, and fixed presets are larger or smaller than the column heading. The Notes column marks each case.

| Platform | Rate as published | 2 vCPU · 8 GiB | 4 vCPU · 8 GiB | Notes |
| --- | --- | --- | --- | --- |
| [Beam](https://www.beam.cloud/pricing) Spot | $0.0063 per vCPU-hour, $0.00135 per GiB-hour | $0.023 | $0.036 | Interruptible, 30 seconds of notice |
| [Oracle Container Instances](https://docs.oracle.com/en-us/iaas/Content/container-instances/overview-of-container-instances.htm) A1 | $0.01 per vCPU-hour, $0.0015 per GB-hour | $0.032 | $0.052 | Arm. Stopping pauses billing |
| [Koyeb](https://www.koyeb.com/docs/reference/instances) eco-xlarge | Fixed sizes, per second | $0.058 | $0.058 | 4 vCPU · 8 GB is the smallest size with 8 GB. Eco instances are offered in three regions. Pro plan $29 a month |
| [Azure Container Instances](https://azure.microsoft.com/en-us/pricing/details/container-instances/) Spot | $0.01215 per vCPU-hour, $0.001335 per GB-hour | $0.035 | $0.059 | Preview. Can be evicted at any time |
| Oracle Container Instances E4 | $0.025 per OCPU-hour (2 vCPU), $0.0015 per GB-hour | $0.037 | $0.062 | Stopping pauses billing |
| [AWS Fargate](https://aws.amazon.com/fargate/pricing/) Spot | $0.0129 per vCPU-hour, $0.0014 per GB-hour | $0.037 | $0.063 | Interruptible, 2 minutes of notice. The price floats |
| [Fly.io](https://fly.io/docs/about/pricing/) shared-cpu-4x | Fixed presets, per second | $0.071 | $0.071 | Shared vCPUs. The 2 vCPU preset stops at 4 GB |
| Beam Shared | $0.011 per vCPU-hour, $0.0055 per GiB-hour | $0.066 | $0.088 | Shared vCPUs |
| [Northflank](https://northflank.com/pricing) | $0.01667 per vCPU-hour, $0.00833 per GB-hour | $0.100 | $0.133 | Billed to the second |
| [Modal](https://modal.com/pricing) functions | $0.0472 per core-hour (a core is 2 vCPU), $0.0080 per GiB-hour | $0.111 | $0.158 | Preemptible. Choosing a region costs 1.15 to 1.75 times more |
| Fly.io performance | Fixed presets, per second | $0.125 | $0.183 | Dedicated vCPUs |
| AWS Fargate | $0.04048 per vCPU-hour, $0.004445 per GB-hour | $0.117 | $0.197 | Per second, one-minute minimum |
| Azure Container Instances | $0.0405 per vCPU-hour, $0.00445 per GB-hour | $0.117 | $0.198 | Billed by the second |
| [Morph Cloud](https://cloud.morph.so/web/subscribe) | $0.05 per unit-hour. A unit is 1 vCPU, 4 GB of RAM and 16 GB of disk, charged on whichever is largest | $0.100 | $0.200 |  |
| [Railway](https://railway.com/pricing) | $0.0278 per vCPU-hour, $0.0139 per GB-hour | $0.167 | $0.222 | Bills the CPU and memory actually used |
| [Novita Agent Sandbox](https://novita.ai/sandbox) | $0.0353 per vCPU-hour, $0.0115 per GiB-hour | $0.163 | $0.233 |  |
| [Render](https://render.com/pricing) | Monthly instance prices, prorated to the second | $0.185 | $0.240 | $135 and $175 a month |
| [DigitalOcean Harness Runtime](https://docs.digitalocean.com/products/managed-agents/agent-harness-runtime/details/pricing/) | $0.044 per vCPU-hour, $0.0095 per GB-hour | $0.164 | $0.252 | CPU billed only when used. Public preview |
| [Freestyle](https://www.freestyle.sh/pricing) | $0.0403 per vCPU-hour, $0.0129 per GiB-hour | $0.184 | $0.264 |  |
| **Beam Performance** | $0.05 per vCPU-hour, $0.01 per GiB-hour | $0.180 | $0.280 | The on-demand list price |
| [Together Code Sandbox](https://www.together.ai/pricing) | $0.0446 per vCPU-hour, $0.0149 per GiB-hour | $0.208 | $0.298 |  |
| [DigitalOcean MicroVMs](https://docs.digitalocean.com/products/microvms/details/pricing/) | $0.022 per vCPU-hour, $0.0085 per GiB-hour | $0.078 (2 vCPU · 4 GiB) | $0.312 (8 vCPU · 16 GiB) | Four fixed sizes. A paused MicroVM pays for storage only |
| [Google Cloud Run](https://cloud.google.com/run/pricing) | $0.0648 per vCPU-hour, $0.0072 per GiB-hour, instance-based | $0.187 | $0.317 | Request-based billing is a third higher |
| [Fly Sprites](https://fly.io/sprites) | $0.0385 per CPU-hour, $0.0219 per GB-hour | $0.252 | $0.329 | Bills the CPU and memory actually used |
| [E2B](https://e2b.dev/pricing) | $0.0504 per vCPU-hour, $0.0162 per GiB-hour | $0.230 | $0.331 | Sessions over 1 hour need the $150-a-month Pro plan |
| [Daytona](https://www.daytona.io/pricing) | $0.0504 per vCPU-hour, $0.0162 per GiB-hour | $0.230 | $0.331 | A stopped sandbox pays for disk only |
| [Blaxel](https://blaxel.ai/pricing) | $0.0414 per GB-hour of memory, CPU included | $0.331 | $0.331 | 8 GB comes with 4 cores |
| [Cloudflare Containers](https://developers.cloudflare.com/containers/pricing/) | $0.072 per vCPU-hour, $0.009 per GiB-hour | $0.216 | $0.360 | CPU billed only when used. Needs the $5-a-month Workers plan |
| [Azure Container Apps](https://azure.microsoft.com/en-us/pricing/details/container-apps/) | $0.0864 per vCPU-hour, $0.0108 per GiB-hour | $0.216 (4 GiB) | $0.432 | Memory is fixed at 2 GiB per vCPU. Scaled to zero costs nothing |
| Modal sandboxes | $0.1419 per core-hour, $0.0240 per GiB-hour | $0.334 | $0.476 | Three times the function rate |
| [AWS Lambda](https://aws.amazon.com/lambda/pricing/) | $0.06 per GB-hour of memory, CPU included | $0.480 | $0.480 | 8 GB comes with about 4.6 vCPUs. Arm is 20% less |
| [IBM Code Engine](https://globalcatalog.cloud.ibm.com/api/v1/2ad2fdd0-bba5-11ea-8966-5d6402fed1c7/plan) | $0.1152 per vCPU-hour, $0.0119 per GB-hour | $0.325 | $0.556 | IBM's catalog also shows a higher rate |
| [AWS Lambda MicroVMs](https://docs.aws.amazon.com/lambda/latest/dg/microvms-launching.html) | $0.1176 per vCPU-hour, $0.0156 per GB-hour | $0.297 (4 GB) | $0.595 | Memory is fixed at 2 GB per vCPU. Suspend keeps memory and disk |
| [Runloop](https://www.runloop.ai/pricing) | $0.108 per CPU-hour, $0.0252 per GB-hour | $0.418 | $0.634 |  |
| [Vercel Sandbox](https://vercel.com/docs/vercel-sandbox/pricing) | $0.128 per active CPU-hour, $0.0212 per GB-hour | $0.341 (4 GB) | $0.682 | CPU billed only when used. Memory is fixed at 2 GB per vCPU |
| [Amazon Bedrock AgentCore Runtime](https://aws.amazon.com/bedrock/agentcore/pricing/) | $0.1505 per vCPU-hour, $0.0199 per GB-hour | $0.460 | $0.761 | CPU billed only when used. Sessions last 8 hours at most |

The table assumes the CPU is busy for the whole hour. Cloudflare, Vercel, Railway, Fly Sprites and DigitalOcean bill CPU only while code uses it, so a workload that mostly waits costs less there than shown. Monthly plan fees come on top at E2B Pro ($150), Modal Team ($250), Runloop Pro ($250) and Beam Team ($89). The $20 Beam Developer plan comes back as $20 of credits.

## Cheapest always-on VMs

A flat-rate plan is the cheapest way to keep a 4 vCPU · 8 GiB machine running, but the two cheapest could not be ordered on 1 December 2026. OVHcloud's $7.60 VPS-1 was out of stock, and Hetzner's €8.99 CX33 has been closed to new orders since June. The cheapest plans that could be ordered were OVHcloud's d2-8 at $25.53 a month and Vultr at $40.

The table ranks low-cost plans of at least 4 vCPU and 8 GB. Euro prices are not converted and exclude VAT. "About" marks an hourly rate multiplied by 730 hours.

| Provider and plan | Size | Per month | Notes |
| --- | --- | --- | --- |
| [OVHcloud US](https://api.us.ovhcloud.com/1.0/order/catalog/formatted/vps?ovhSubsidiary=US) VPS-1 | 4 vCPU · 8 GB · 75 GB | $7.60 | Out of stock in both US datacentres on 1 December 2026. Its replacement range starts at 2 vCores · 4 GB for $5.35 |
| [Hetzner](https://www.hetzner.com/cloud/cost-optimized/) CX33 | 4 shared vCPU · 8 GB · 80 GB | €8.99 | EU only. Closed to new orders since 26 June 2026 |
| [OVHcloud US](https://us.ovhcloud.com/legal/sla/public-cloud/) Public Cloud d2-8 | 4 vCores · 8 GB · 50 GB | $25.53 | Or $0.0461 an hour. A shelved instance pays only for its snapshot. A public IPv4 address is $0.00319 an hour extra |
| Hetzner CPX32 | 4 shared vCPU · 8 GB · 160 GB | €30.49 | Helsinki price. €35.99 in Germany. The US plan, CPX31, is €62.99 |
| [Scaleway](https://api.scaleway.com/product-catalog/v2alpha1/public-catalog/products) DEV1-L | 4 shared vCPU · 8 GiB | about €31 | Paris, €0.0428 an hour. No SLA on this plan |
| [Oracle](https://apexapps.oracle.com/pls/apex/cetools/api/v1/products/?currencyCode=USD) A1 Flex | 4 Arm vCPU · 8 GB, disk extra | about $38 | $0.052 an hour. Preemptible is 50% less. Stopping pauses billing |
| [Vultr](https://api.vultr.com/v2/plans) Regular | 4 vCPU · 8 GB · 160 GB | $40 | $0.055 an hour. Billed while stopped. Orderable in 26 of 33 regions |
| [DigitalOcean](https://www.digitalocean.com/pricing/droplets) Basic | 4 vCPU · 8 GiB · 160 GiB | $48 | Billed by the second, and while powered off |
| [Akamai (Linode)](https://www.akamai.com/cloud/pricing) 8 GB | 4 vCPU · 8 GB · 160 GB | $48 | Billed while powered off. Available in all 33 regions |
| Oracle E5 Flex | 4 vCPU · 8 GB, disk extra | about $55 | $0.076 an hour, preemptible $0.038. Stopping pauses billing |
| [Amazon Lightsail](https://aws.amazon.com/lightsail/pricing/) | 4 vCPU · 16 GB · 320 GB | $84 | Burstable. The 2 vCPU · 8 GB bundle is $44 |
| [Azure](https://prices.azure.com/api/retail/prices) B4als v2 | 4 vCPU · 8 GiB, disk extra | about $97 | Burstable, $0.133 an hour. Spot $0.120, 3-year savings plan $0.060 |
| [Google Cloud](https://gcloud-compute.com/) n4-highcpu-4 | 4 vCPU · 8 GB, disk extra | about $112 | $0.153 an hour, Spot $0.087. From a third-party price list, not Google's page |
| Azure D4as v6 | 4 vCPU · 16 GiB, disk extra | about $133 | $0.182 an hour, Spot $0.038 |

- Most of these bill a VM whether it is on or off. Hetzner, DigitalOcean, Vultr, Akamai and Lightsail all charge for a powered-off server. Oracle pauses billing on stop, and Azure stops billing once the VM is deallocated.
- The cheapest plans share their vCPUs. With dedicated vCPUs, 2 vCPU · 8 GB costs €36.99 at Hetzner in Helsinki, $60 at Vultr and $63 at DigitalOcean.
- At the smallest size, 1 vCPU · 1 GB plans cost $5 at Vultr and Akamai, $6 at DigitalOcean and $7 at Lightsail. Beam's smallest VM left on all month is $43.80 on Performance, $12.05 on Shared and $5.58 on Spot.
- Hetzner changed its prices on 1 April and 15 June 2026 and cut Helsinki prices by 15% on 10 November.

## GPUs

Beam's H100 at $3.44 per GPU-hour is half the AWS On-Demand price of $6.88 and 12% under the $3.91 median that a price aggregator reports across 46 providers. Specialist GPU clouds list H100s from $2.25, and the Runpod Community Cloud starts at $1.99.

### H100, 80 GB

| Provider | Offer | On demand, per GPU-hour | Cheapest listed alternative |
| --- | --- | --- | --- |
| [TensorDock](https://tensordock.com/) | H100 SXM5, marketplace | from $2.25 |  |
| [Vast.ai](https://vast.ai/pricing) | Marketplace, single-GPU offers | about $2.34 median, $1.74 to $3.88 | Interruptible about $1.70 |
| [Koyeb](https://www.koyeb.com/pricing) | H100 instance with 15 vCPU and 180 GB | $2.50 |  |
| [Hyperstack](https://www.hyperstack.cloud/gpu-pricing) | H100 PCIe | $2.70 | Spot $2.00, reserved from $1.75 |
| [Northflank](https://northflank.com/pricing) | H100, sold 8 per container | $2.74 |  |
| [Runpod](https://www.runpod.io/pricing) pods | H100 PCIe, Secure Cloud | $2.89 | Community Cloud from $1.99 |
| [Thunder Compute](https://www.thundercompute.com/pricing) | H100 SXM | $3.20 |  |
| [Cerebrium](https://www.cerebrium.ai/pricing) | Serverless, CPU and RAM billed on top | $3.40 |  |
| **[Beam](https://www.beam.cloud/pricing)** | On-demand machine, vCPU, RAM and NVMe included | from $3.44 |  |
| [Lambda](https://lambda.ai/pricing) | 1x H100 PCIe. The SXM card is $4.89 | $3.79 |  |
| [Modal](https://modal.com/pricing) | Serverless, CPU and RAM billed on top | $3.95 |  |
| [Together AI](https://www.together.ai/pricing) | HGX H100 cluster, sold 8 GPUs at a time | $3.99 | Preemptible $2.00 |
| [DigitalOcean](https://www.digitalocean.com/pricing/gpu-droplets) | GPU Droplet | $4.41 | 12-month reserved $3.26 |
| [Nebius](https://nebius.com/prices) | HGX H100 | $4.50 | Preemptible from $0.79 |
| [Crusoe](https://crusoe.ai/cloud/pricing) | H100 HGX, new price from 1 December 2026 | $4.50 |  |
| [fal](https://fal.ai/pricing) | Serverless | $4.50 | "As low as" $2.49 |
| [Replicate](https://replicate.com/pricing) | Serverless | $5.49 |  |
| [Verda](https://verda.com/pricing) | 1x H100 SXM5 | $5.51 | Spot $2.75 |
| Runpod Serverless | H100 PRO | $5.89 |  |
| [AWS Capacity Blocks](https://aws.amazon.com/ec2/capacityblocks/pricing/) | p5.4xlarge booked for 1 to 182 days, paid upfront | $5.97 |  |
| [Baseten](https://www.baseten.co/pricing/) | Serverless | $6.50 |  |
| **[AWS On-Demand](https://aws.amazon.com/ec2/pricing/on-demand/)** | p5.4xlarge: 1x H100, 16 vCPU, 256 GiB | $6.88 | Spot $4.67, 3-year reserved $2.97 |
| [Azure](https://azure.microsoft.com/en-us/pricing/details/virtual-machines/linux/) | NC40ads H100 v5 | $6.98 | Spot $1.56, 3-year reservation $3.84 |
| [CoreWeave](https://www.coreweave.com/pricing) | 8x HGX H100 instance | $8.07 | Spot $2.78 |
| [Oracle](https://www.oracle.com/cloud/price-list/) | BM.GPU.H100.8, 8 GPUs | $10.00 |  |
| [Google Cloud](https://cloud.google.com/products/compute/pricing/accelerator-optimized) | a3-highgpu-8g, 8 GPUs | $11.06 | Spot $6.59, 3-year commitment $4.86 |

### RTX 4090 and other 24 GB cards

AWS sells no RTX 4090. Its 24 GB cards are the L4 and the A10G.

| Provider | Card and offer | On demand, per GPU-hour | Cheapest listed alternative |
| --- | --- | --- | --- |
| TensorDock | RTX 4090, marketplace | from $0.35 |  |
| [Salad](https://salad.com/pricing) | RTX 4090, high priority | $0.44 | $0.16 at batch priority, can be preempted |
| Vast.ai | RTX 4090, marketplace | about $0.46 median, $0.07 to $0.61 | Interruptible about $0.39 |
| **Beam** on-demand machine | RTX 4090, vCPU, RAM and NVMe included | from $0.66 |  |
| **Beam** serverless | RTX 4090, GPU only | $0.69 |  |
| Koyeb | L4 instance | $0.70 |  |
| Google Cloud | g2-standard-4, L4 | $0.71 | Spot $0.42 |
| Runpod Serverless | 24 GB tier: L4, A5000 or 3090 | $0.75 |  |
| Modal | L4, CPU and RAM billed on top | $0.80 |  |
| Northflank | L4 | $0.80 |  |
| **AWS** | g6.xlarge: L4, 4 vCPU, 16 GiB | $0.805 | Spot $0.66, 3-year reserved $0.37 |
| Runpod pods | RTX 4090, Secure Cloud | $0.89 | Community Cloud $0.34 |
| **AWS** | g5.xlarge: A10G, 4 vCPU, 16 GiB | $1.006 | Spot $0.79, 3-year reserved $0.43 |
| Lambda | A10 with 30 vCPU and 226 GiB | $1.29 |  |

- Beam's serverless $0.69 covers the GPU alone. With 4 vCPU and 16 GiB attached, Beam's own example comes to $1.77 an hour. The AWS instances of that size cost $0.805 and $1.006 with an L4 or an A10G in place of the 4090.
- Beam's on-demand GPU prices are marked "from" and sit beside a price chart, so they move. Beam's [serverless GPU page](https://www.beam.cloud/serverless-gpu) shows the RTX 4090 machine at $0.44 with 8 vCPU and 64 GB, while the pricing page and the home page say from $0.66. The table uses $0.66.
- The medians are from [getdeploying.com](https://getdeploying.com/gpus/nvidia-h100), a price aggregator, on 1 December 2026: $3.91 for an H100 across 46 providers and $0.47 for an RTX 4090.

The rows are not like for like. Cerebrium and Modal bill CPU and RAM on top of the GPU. Northflank, CoreWeave, Oracle and Google sell H100s only in machines of 8, shown here per GPU. Beam does not state the vCPU and RAM of its H100 machine.

## CI/CD runners

Beam's 4 vCPU runner costs $0.28 an hour with 8 GiB. With 16 GiB it costs $0.36, half of GitHub's 4-core, 16 GB runner at $0.72. Four services are cheaper: RunsOn on AWS Spot, Ubicloud, Namespace and Morph.

| Service | 4 vCPU Linux x64 runner | Per minute | Per hour | Notes |
| --- | --- | --- | --- | --- |
| [RunsOn](https://runs-on.com/pricing/) | 4 vCPU on AWS Spot, in your own AWS account | $0.0013 | $0.078 | Plus a licence from €300 a year. Includes a 30 GB disk |
| [Ubicloud](https://www.ubicloud.com/docs/about/pricing) | 4 vCPU · 16 GB, standard | $0.0025 | $0.15 | Premium runners are $0.004 a minute |
| [Namespace](https://namespace.so/pricing) | 4 vCPU · 8 GB | $0.004 | $0.24 | Prepaid inside a $100-a-month plan. Overage is $0.006 |
| [Morph Cloud](https://cloud.morph.so/web/subscribe) | 4 vCPU · 8 GB · 80 GB disk | $0.0042 | $0.25 | Morph lists this runner at 5 units an hour, $0.05 a unit |
| **[Beam](https://www.beam.cloud/use-cases/github-actions)** | 4 vCPU · 8 GiB · 50 GiB disk | $0.0047 | $0.28 | Billed by the second. The 16 GiB runner is $0.006 a minute |
| [WarpBuild](https://www.warpbuild.com/pricing) | 4 vCPU · 16 GB | $0.008 | $0.48 |  |
| [AWS CodeBuild](https://aws.amazon.com/codebuild/pricing/) | general1.medium, 4 vCPU · 8 GiB | $0.010 | $0.60 | Rounded up to the minute |
| [GitHub Actions](https://docs.github.com/en/billing/reference/actions-runner-pricing) | 4-core larger runner · 16 GB | $0.012 | $0.72 | Each job is rounded up to a whole minute. The 2-core runner is $0.006 |
| [CircleCI](https://circleci.com/pricing/) | Large, 4 CPU · 8 GB | $0.012 | $0.72 | 20 credits a minute |
| [Depot](https://depot.dev/pricing) | 4 vCPU · 16 GB | $0.012 | $0.72 |  |
| [Buildkite](https://buildkite.com/pricing) hosted agents | 4 vCPU · 16 GB | $0.016 | $0.96 | Metered to the second |
| [GitLab.com](https://docs.gitlab.com/ci/pipelines/compute_minutes/) | Medium, 4 vCPU · 16 GB | $0.020 | $1.20 | $10 per 1,000 compute minutes at cost factor 2 |
| [Bitbucket Pipelines](https://www.atlassian.com/software/bitbucket/pricing) | 2x step, 4 CPU · 8 GB | $0.020 | $1.20 |  |

- Beam's [runner docs](https://docs.beam.cloud/v2/vm/github-runners) price runners at the Performance rate. They list no runner on the Shared or Spot tier.
- GitHub's planned $0.002-a-minute fee for self-hosted runners is postponed with no new date, so a runner you host yourself on AWS costs only the instance. A c6a.xlarge on Spot was $0.067 an hour.
- [Blacksmith](https://www.blacksmith.sh/pricing) prints $0.004 a minute for 2 vCPU and no 4 vCPU price. BuildJet has shut down.

GitHub's postponement of the self-hosted fee is in its [2026 pricing changes note](https://github.com/resources/insights/2026-pricing-changes-for-github-actions).

## Storage and egress

Beam bills neither storage nor egress today. On AWS a 50 GiB VM carries $7.65 a month in disk and address charges before any traffic.

| Item | Beam | AWS, US East (N. Virginia) |
| --- | --- | --- |
| VM disk | Not billed yet. Planned rate is $0.0001 per GB-hour on data stored, about $0.073 per GB-month, with no free allowance | EBS gp3 at $0.08 per GB-month on the size provisioned |
| A 50 GB disk for a month | $0 today, up to $3.65 at the planned rate | $4.00, charged while the instance is stopped too |
| Other storage | Storage volumes are included on every plan | S3 Standard $0.023 per GB-month, EFS Standard $0.30 per GB-month |
| Data out to the internet | No egress or bandwidth fees on any plan | First 100 GB a month free across the account, then $0.09 per GB up to 10 TB |
| Public IPv4 address | The pricing page lists no address charge and does not say whether a VM gets its own IPv4 address | $0.005 an hour, $3.65 for a full month |

- A stopped AWS instance has no instance charge, and its disk and any Elastic IP keep billing. AWS says a stop or a start can take a few minutes.
- AWS On-Demand Linux is also billed by the second, with a 60-second minimum, so the per-second billing itself is not what separates the two.
- Egress on other platforms, per GB: Fly.io $0.02, Cloudflare $0.025 after 1 TB, Modal $0.04, Railway $0.05, Northflank $0.06, Render and Vercel $0.15.

Sources: [Beam pricing](https://www.beam.cloud/pricing), the [AWS price list](https://aws.amazon.com/ec2/pricing/on-demand/), [AWS VPC pricing](https://aws.amazon.com/vpc/pricing/) and the [EC2 stop and start guide](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/how-ec2-instance-stop-start-works.html).

## Sources

All pages were read on 1 December 2026. Prices for other providers are linked from their table rows.

- **Beam Cloud:** [pricing](https://www.beam.cloud/pricing), [home page](https://www.beam.cloud/), [virtual machines](https://www.beam.cloud/virtual-machines), [serverless GPU](https://www.beam.cloud/serverless-gpu), [GitHub Actions runners](https://www.beam.cloud/use-cases/github-actions), and the docs on [capacity tiers](https://docs.beam.cloud/v2/compute/capacity-tiers), [runners](https://docs.beam.cloud/v2/vm/github-runners) and [pricing and billing](https://docs.beam.cloud/v2/resources/pricing-and-billing).
- **AWS prices:** the [EC2 price list for US East (N. Virginia)](https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/AmazonEC2/current/us-east-1/index.csv) published 1 December 2026, the [Spot price feed](https://website.spot.ec2.aws.a2z.com/spot.json) behind the [Spot pricing page](https://aws.amazon.com/ec2/spot/pricing/), and the price lists for Lambda, Fargate, CodeBuild, S3, EFS, VPC and data transfer.
- **AWS rules:** [On-Demand billing](https://aws.amazon.com/ec2/pricing/on-demand/), [stopping and starting instances](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/how-ec2-instance-stop-start-works.html), [Spot interruption notices](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/spot-instance-termination-notices.html), [Savings Plans](https://docs.aws.amazon.com/savingsplans/latest/userguide/plan-types.html), [burstable instance baselines](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/burstable-credits-baseline-concepts.html), [Lambda memory and CPU](https://docs.aws.amazon.com/lambda/latest/dg/configuration-memory.html), [Fargate pricing](https://aws.amazon.com/fargate/pricing/) and [Capacity Blocks](https://aws.amazon.com/ec2/capacityblocks/pricing/).
- **GPU cross-check:** the [H100](https://getdeploying.com/gpus/nvidia-h100) and [RTX 4090](https://getdeploying.com/gpus/nvidia-rtx-4090) listings on getdeploying.com.

Figures to treat with care:

- Spot prices are one reading. AWS Spot moves by instance type and zone, Beam's on-demand GPU prices move, and the Vast.ai figures are one snapshot of its live offers.
- AWS reserved prices are Standard Reserved Instances with no upfront payment. Savings Plans give similar discounts, up to 72% by AWS's own figure, and were not priced separately.
- AWS burstable instances give a baseline of 10 to 40% of each vCPU. Sustained use above it costs $0.04 to $0.05 more per vCPU-hour in unlimited mode.
- OVHcloud's $7.60 VPS and Hetzner's €8.99 CX33 are listed prices that could not be ordered on 1 December 2026.
- Oracle's and Vultr's SLA pages refused automated reading, so their uptime commitments are not confirmed here. No provider's capacity was tested with a real account.
- Crusoe's page prints its price table without row labels, so its H100 figure rests on reading the rows in order.
- Azure prices come from Microsoft's public retail price API for East US, and Google's from its us-central1 tables.
- Prices exclude tax, and the euro prices exclude VAT.
- Free credits, volume discounts and negotiated rates are left out for every provider.

# Part 2: raw data and evidence

## A. Method

- **Dates.** 1 December 2026: Beam, AWS, the competing platforms, VMs, GPUs, CI runners, and the API stability of VM clouds and usage-billed platforms. 2 December 2026: on-demand products at the established clouds, GPU provider stability and unit prices.
- **AWS.** Read from AWS's own public price files, with no account:
  - On-demand, the file the EC2 pricing page loads: `https://b0.p.awsstatic.com/pricing/2.0/meteredUnitMaps/ec2/USD/current/ec2-ondemand-without-sec-sel/US%20East%20(N.%20Virginia)/Linux/index.json` (gzip-encoded).
  - Full price list with Reserved terms and EBS: `https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/AmazonEC2/current/us-east-1/index.csv` (about 300 MB, published 2026-12-01T00:46:33Z). The same URL pattern serves `AWSLambda` (2026-11-25), `AmazonECS` (2026-11-25), `CodeBuild` (2026-09-11), `AWSDataTransfer` (2026-11-19), `AmazonVPC` (2026-11-30), `AmazonS3` (2026-11-29) and `AmazonEFS` (2026-11-25).
  - Spot, all regions: `https://website.spot.ec2.aws.a2z.com/spot.json`, read 1 December 2026 about 13:22 GMT.
  - Fargate Spot: `https://dftu77xade0tc.cloudfront.net/fargate-spot-prices.json`.
  - In the EC2 CSV the on-demand rows for p5, p4d and p6 read 0.0, so those come from the first file.
- **Reserved prices** are Standard Reserved Instances, effective hourly rate, with any upfront payment spread over the term.
- **AWS unit rates** are a least-squares fit of price = a x vCPU + b x GiB over the large, xlarge and 2xlarge sizes of a compute, a general and a memory family. Fit error for On-Demand and Reserved is under 2%. Spot does not fit a two-rate model (errors of 17 to 59%).
- **Other public price APIs used, no key needed:** Vultr `https://api.vultr.com/v2/plans`, Akamai/Linode `https://api.linode.com/v4/linode/types`, Oracle `https://apexapps.oracle.com/pls/apex/cetools/api/v1/products/?currencyCode=USD`, Azure `https://prices.azure.com/api/retail/prices`, OVHcloud `https://api.us.ovhcloud.com/1.0/order/catalog/formatted/vps?ovhSubsidiary=US`, Scaleway `https://api.scaleway.com/product-catalog/v2alpha1/public-catalog/products`.
- **Everything else** was read from the provider's own pricing page, docs, changelog, SLA page or status page by research agents.
- **Refused pages are not worked around.** Where a page returned 403 or a redirect loop to an automated fetch, the figure is listed as not verified. The exception is the first pass on 1 December, where OVHcloud's and Scaleway's pages were read with curl after the normal fetch failed. Those figures are marked [curl] in Part 3, note N12.
- **Google Cloud** pricing pages would not render, so every Google figure is from gcloud-compute.com, a third-party list last updated 29 November 2026, which says its accuracy is not guaranteed.

### Not verified

- **Oracle:** the pricing page and the SLA page (403). Not confirmed: the compute SLA percentage, and that Container Instances carry no surcharge over the compute shape price.
- **Vultr:** the pricing page, SLA and status history (403). Prices are from its plans API.
- **Google Cloud:** official per-vCPU and per-GB rates, separate per-GPU prices, the a3-highgpu-1g on-demand price on Google's own page, and whether Cloud Run allows 16 GiB on 2 vCPU.
- **Capacity and stock:** no provider was tested with a real account. Single-H100 stock is unverified everywhere except Vast.ai, whose public API showed three offers.
- **Hetzner:** whether the API also blocks CX33 creation, whether CPX is really blocked, and when the plans return.
- **OVHcloud:** whether a stopped VPS is billed, whether a VPS can be cancelled without the emailed token, the billing increment (sources conflict: per second or hourly), live capacity for Public Cloud flavors.
- **Azure:** whether NC40ads H100 v5 is the NVL card, the VM SLA for that size, Container Apps general-availability date and Sandboxes status.
- **Beam:** vCPU and memory of its on-demand H100 machine, launch dates of its VMs and CI runners, why its open-source repo now returns 404, regions.
- **Lambda:** no published SLA. **Crusoe:** SLA text did not render, and its H100 price was read from a table without row labels.
- **Blacksmith:** 4 vCPU price. **Depot:** billing granularity. **Namespace:** Arm price.
- **AWS:** no written, AWS-wide API backward-compatibility policy was found beyond the 12-month clause in the Customer Agreement. The Bedrock AgentCore SLA page returned 404.

## B. Beam Cloud

Sources: https://www.beam.cloud/pricing, https://www.beam.cloud/ (home page), the product pages under beam.cloud, and docs.beam.cloud. Read 1 and 2 December 2026.

### The home page "Member prices" list (the list the report starts from)

Heading text: "Compute is billed by the second and stops when a VM is paused. No egress fees."

| Product | Size | Per hour |
|---|---|---|
| Sandbox | 2 vCPU, 8 GiB | $0.18 |
| Virtual Machine (new) | 4 vCPU, 8 GiB, 50 GiB disk | $0.28 |
| CI/CD Runner (new) | 4 vCPU, 8 GiB runner | $0.28 |
| Serverless RTX 4090 | GPU only | $0.69 |
| On-demand 1x H100 | per GPU | $3.44 |
| Function | 1 vCPU, 1 GiB | $0.06 |
| Endpoint | 2 vCPU, 2 GiB | $0.12 |
| Task Queue | 2 vCPU, 4 GiB worker | $0.14 |
| Storage | planned, per used GB | $0.0001 |
| Smallest VM | 1 vCPU, 1 GiB, 50 GiB disk | $0.06 |

Footnote: "USD, billed by usage. Storage is not billed yet." Every CPU price equals $0.05 per vCPU-hour plus $0.01 per GiB-hour.

### CPU tiers (pricing page)

| Tier | Per vCPU-hour | Per GiB-hour | 4 vCPU, 8 GiB VM | Terms |
|---|---|---|---|---|
| Performance | $0.05 | $0.01 | $0.28 | "No CPU sharing. Not interrupted." "New accounts default to Performance." |
| Shared | $0.011 | $0.0055 | $0.088 | "Shared vCPUs. Not interrupted. Up to 8 vCPU / 16 GiB." |
| Spot | $0.0063 | $0.00135 | $0.036 | "May be interrupted. Restart interrupted VMs manually." |

- "For VMs, sandboxes and CPU functions. Select a tier to see its prices across the page." "You choose a tier for each workload."
- Docs (capacity tiers): Spot "may be interrupted with 30 seconds' notice". Spot functions and sandboxes fail if no capacity frees up within 20 minutes. A Spot VM gets a 30-second graceful shutdown, keeps its disk and loses memory. Tiered VMs need at least 1 vCPU and 1 GiB. A workload keeps its tier's prices from its first run.
- No interruption rate is published.

### Other rates

| Item | Rate |
|---|---|
| CPU attached to a serverless GPU, every tier | $0.18972 per vCPU-hour ("$0.000105 per core" per second, a core being 2 vCPU) |
| Memory attached to a serverless GPU | $0.0198 per GiB-hour ($0.0000055 per GiB-second) |
| Serverless RTX 4090, 24 GB | $0.69 per hour ($0.000192 per second) |
| Serverless RTX 5090, 32 GB | $1.09 per hour ($0.000303 per second), needs a committed-spend agreement |
| Bring your own cloud, management fee | $0.019 per vCPU-hour, $0.009 per GB-hour, egress free. Example: a g5.2xlarge on AWS is $0.44 an hour in Beam fees |
| Storage | Not billed yet. Planned $0.0001 per GB-hour on data stored, no free allowance, 1 GB = 1 billion bytes, charged while compute is stopped too |
| Egress | "There are no egress or bandwidth fees on any plan." |

Beam's own cost examples: an RTX 4090 endpoint with 2 physical cores (4 vCPU) and 16 GiB is $1.77 an hour ($0.69 GPU + $0.76 CPU + $0.32 RAM). 8 hours on an H100 is $27.52. A VM at 160 hours a month is $9.60. A 2 vCPU, 8 GiB sandbox at 160 hours is $28.80.

### On-demand GPU machines (pricing page, per GPU-hour, "including vCPU, RAM and NVMe drives")

Prices are marked "from" (or "last") and sit beside a 24h / 7d / 30d price chart, so they move.

| GPU | GPU memory | Machine | Price |
|---|---|---|---|
| B200 | 180 GB | 8x | from $11.00 |
| H200 | 141 GB | 8x | from $4.79 |
| H100 | 80 GB | 1x | from $3.44 |
| B300 | 288 GB | 1x, spot | from $3.21 |
| V100 32GB | 32 GB | 1x | from $2.57 |
| GH200 | 96 GB | 1x | last $2.52 |
| RTX PRO 6000 | 96 GB | 1x | from $2.41 |
| A40 | 48 GB | 1x | from $2.05 |
| A10 | not stated | 1x | from $1.71 |
| A5000 | 24 GB | 1x | from $1.56 |
| A100 80GB | 80 GB | 8x | from $1.49 |
| A10 | 24 GB | 1x | from $1.42 |
| A6000 | 48 GB | 1x | from $1.20 |
| L40S | 48 GB | 1x | from $1.08 |
| L4 | 24 GB | not stated | last $1.05 |
| A100 40GB | 40 GB | 1x, spot | from $1.03 |
| L40 | 48 GB | 1x | from $0.98 |
| RTX 4000 Ada | 20 GB | 1x | last $0.87 |
| RTX 6000 Ada | 48 GB | 1x | from $0.81 |
| RTX 5090 | 32 GB | not stated | last $0.77 |
| RTX 6000 | 24 GB | 1x | from $0.76 |
| RTX 4090 | 24 GB | 1x | from $0.66 |
| A4000 | 16 GB | 1x | from $0.17 |

- Clusters (H100, H200, B200, B300 SXM, 8-GPU nodes, InfiniBand, reserved monthly or yearly): "Contact us".
- Page conflicts: the serverless GPU page shows the on-demand RTX 4090 machine (8 vCPU, 64 GB included) at $0.44 an hour ($10.56 a day), and its FAQ says on-demand GPUs run "from $0.54/hr". The VM page says VMs are CPU-only while the docs say "One GPU can be added with `--gpu RTX4090`".

### Plans

| Plan | Fee | Includes |
|---|---|---|
| Developer | $20 a month | $20 of credits each month, 1 seat, 30 concurrent vCPUs, 5 GPUs, 30 days of logs, community support |
| Team | $89 a month plus usage | 3 seats ($25 per extra seat), 1,000 concurrent vCPUs, 50 GPUs, live chat |
| Growth | Contact | Unlimited seats, custom limits, 1 year of logs, private Slack channel |

"Purchased credits don't expire." Unused monthly credits expire at renewal. "Running more than $10K/mo? Volume discounts are available." Paused or stopped VMs do not count toward the concurrency limit.

### Billing and product facts

- Serverless: "billed by the millisecond while your code is running", including `on_start` and keep-warm time. Start-up and image pulls are not billed. Default keep-warm: endpoints 180 s, task queues 10 s, pods 600 s. Endpoints are for tasks of "180 seconds or less".
- Sandboxes: "Pay by the millisecond, only when the sandbox is running." Python defaults: 600-second lifetime, 1 CPU, 128 MiB. They "start in about half a second".
- VMs: "Billed per second while running, with no compute charges while stopped." Stop keeps the disk; pause keeps disk, RAM and processes. Disk is 50 GiB over the base image by default, up to 100 GiB. `--ttl` sets idle sleep. Default VM is 4 CPU, 8 GiB.
- CI runners (docs): priced at the Performance tier, billed by the second, VM deleted when the job ends, 100 concurrent runners by default.

| Runner label | Size | Per minute |
|---|---|---|
| beam-2vcpu-ubuntu-2404 | 2 vCPU, 8 GiB, 50 GiB | $0.003 |
| beam-4vcpu-ubuntu-2404 | 4 vCPU, 16 GiB, 50 GiB | $0.006 |
| 8 vCPU | 32 GiB, 50 GiB | $0.012 |
| 16 vCPU | 64 GiB, 50 GiB | $0.024 |
| 32 vCPU | 128 GiB, 50 GiB | $0.048 |

The home page lists a 4 vCPU, 8 GiB runner at $0.28 an hour, which the docs table does not contain. Beam's own comparison at 2 vCPU: Beam $0.003, GitHub $0.006, Blacksmith $0.004 per minute.

### Stability evidence

- Interface: a workspace REST API at `https://app.beam.cloud/api/v1` covering apps, deployments, tasks, containers and databases. It has no VM create, stop, start or delete routes. VM lifecycle is in the SDKs: Python `beam-client` 0.2.243 (uploaded 2026-11-28) and JavaScript `@beamcloud/beam-js` 1.1.6.
- "Beam V1 was deprecated on September 16, 2024, and all V1 data and deployments have been deleted." No notice period stated. No written deprecation policy, and beam.cloud/changelog returns 404.
- The open-source runtime repo `beam-cloud/beta9` returned 404 on 2 December 2026, as did the docs self-hosting page. pkg.go.dev still shows a version published 24 November 2026, licence AGPL-3.0, with advisory GO-2026-4390.
- No SLA found. status.beam.cloud shows all systems operational, and its newest posted incident is 17 June 2025.
- Company: founded 2021, Y Combinator Winter 2022, "Team Size: 5". Investors shown include YC, Tiger Global and Charge Ventures.

## C. AWS, US East (N. Virginia), Linux

### C1. Instance prices, per hour

Spot is the feed price on 1 December 2026. "1-yr" and "3-yr" are Standard Reserved, no upfront. "3-yr AU" is all upfront.

**Burstable (t families)**

| Instance | CPU | vCPU | GiB | On-Demand | Spot | 1-yr | 3-yr | 3-yr AU |
|---|---|---|---|---|---|---|---|---|
| t4g.micro | Arm | 2 | 1 | 0.0084 | 0.0024 | 0.0053 | 0.0036 | 0.0032 |
| t3a.micro | AMD | 2 | 1 | 0.0094 | 0.0027 | 0.0059 | 0.0041 | 0.0035 |
| t3.micro | Intel | 2 | 1 | 0.0104 | 0.0028 | 0.0065 | 0.0045 | 0.0039 |
| t9g.micro | Arm | 2 | 1 | 0.0104 | 0.0022 |  |  |  |
| t8i.micro | Intel | 2 | 1 | 0.0125 | 0.0029 |  |  |  |
| t4g.small | Arm | 2 | 2 | 0.0168 | 0.0057 | 0.0105 | 0.0073 | 0.0063 |
| t3a.small | AMD | 2 | 2 | 0.0188 | 0.0051 | 0.0118 | 0.0081 | 0.0071 |
| t3.small | Intel | 2 | 2 | 0.0208 | 0.0054 | 0.0130 | 0.0090 | 0.0078 |
| t9g.small | Arm | 2 | 2 | 0.0208 | 0.0057 |  |  |  |
| t8i.small | Intel | 2 | 2 | 0.0250 | 0.0062 |  |  |  |
| t4g.medium | Arm | 2 | 4 | 0.0336 | 0.0160 | 0.0211 | 0.0145 | 0.0126 |
| t3a.medium | AMD | 2 | 4 | 0.0376 | 0.0126 | 0.0236 | 0.0162 | 0.0142 |
| t3.medium | Intel | 2 | 4 | 0.0416 | 0.0131 | 0.0261 | 0.0180 | 0.0156 |
| t9g.medium | Arm | 2 | 4 | 0.0417 | 0.0134 |  |  |  |
| t8i.medium | Intel | 2 | 4 | 0.0499 | 0.0186 |  |  |  |
| t4g.large | Arm | 2 | 8 | 0.0672 | 0.0226 | 0.0421 | 0.0290 | 0.0253 |
| t3a.large | AMD | 2 | 8 | 0.0752 | 0.0225 | 0.0471 | 0.0325 | 0.0283 |
| t3.large | Intel | 2 | 8 | 0.0832 | 0.0224 | 0.0522 | 0.0359 | 0.0313 |
| t4g.xlarge | Arm | 4 | 16 | 0.1344 | 0.0576 | 0.0843 | 0.0580 | 0.0505 |
| t3a.xlarge | AMD | 4 | 16 | 0.1504 | 0.0407 | 0.0943 | 0.0650 | 0.0565 |
| t3.xlarge | Intel | 4 | 16 | 0.1664 | 0.0387 | 0.1043 | 0.0719 | 0.0626 |
| t4g.2xlarge | Arm | 8 | 32 | 0.2688 | 0.0873 | 0.1686 | 0.1161 | 0.1010 |
| t3a.2xlarge | AMD | 8 | 32 | 0.3008 | 0.0724 | 0.1886 | 0.1299 | 0.1131 |
| t3.2xlarge | Intel | 8 | 32 | 0.3328 | 0.0751 | 0.2086 | 0.1438 | 0.1251 |

**Compute optimized, 2 GiB per vCPU**

| Instance | CPU | vCPU | GiB | On-Demand | Spot | 1-yr | 3-yr | 3-yr AU |
|---|---|---|---|---|---|---|---|---|
| c6g.medium | Arm | 1 | 2 | 0.0340 | 0.0135 | 0.0214 | 0.0147 | 0.0128 |
| c7g.medium | Arm | 1 | 2 | 0.0363 | 0.0155 | 0.0239 | 0.0159 | 0.0139 |
| c6gd.medium | Arm | 1 | 2 | 0.0384 | 0.0082 | 0.0242 | 0.0166 | 0.0144 |
| c8g.medium | Arm | 1 | 2 | 0.0399 | 0.0114 | 0.0263 | 0.0175 | 0.0153 |
| c7a.medium | AMD | 1 | 2 | 0.0513 | 0.0143 | 0.0340 | 0.0226 | 0.0197 |
| c8a.medium | AMD | 1 | 2 | 0.0539 | 0.0130 |  |  |  |
| c6g.large | Arm | 2 | 4 | 0.0680 | 0.0251 | 0.0428 | 0.0294 | 0.0256 |
| c7g.large | Arm | 2 | 4 | 0.0725 | 0.0342 | 0.0478 | 0.0319 | 0.0277 |
| c6a.large | AMD | 2 | 4 | 0.0765 | 0.0258 | 0.0506 | 0.0337 | 0.0293 |
| c6gd.large | Arm | 2 | 4 | 0.0768 | 0.0267 | 0.0484 | 0.0332 | 0.0289 |
| c8g.large | Arm | 2 | 4 | 0.0798 | 0.0248 | 0.0526 | 0.0350 | 0.0305 |
| c7i-flex.large | Intel | 2 | 4 | 0.0848 | 0.0264 | 0.0561 | 0.0373 | 0.0325 |
| c5.large | Intel | 2 | 4 | 0.0850 | 0.0235 | 0.0540 | 0.0360 | 0.0310 |
| c6i.large | Intel | 2 | 4 | 0.0850 | 0.0291 | 0.0562 | 0.0374 | 0.0326 |
| c7i.large | Intel | 2 | 4 | 0.0892 | 0.0259 | 0.0590 | 0.0393 | 0.0342 |
| c8i.large | Intel | 2 | 4 | 0.0937 | 0.0263 |  |  |  |
| c7a.large | AMD | 2 | 4 | 0.1026 | 0.0261 | 0.0679 | 0.0452 | 0.0393 |
| c8a.large | AMD | 2 | 4 | 0.1078 | 0.0289 |  |  |  |
| c6g.xlarge | Arm | 4 | 8 | 0.1360 | 0.0751 | 0.0857 | 0.0588 | 0.0511 |
| c7g.xlarge | Arm | 4 | 8 | 0.1450 | 0.0771 | 0.0955 | 0.0637 | 0.0554 |
| c6a.xlarge | AMD | 4 | 8 | 0.1530 | 0.0666 | 0.1012 | 0.0674 | 0.0586 |
| c6gd.xlarge | Arm | 4 | 8 | 0.1536 | 0.0591 | 0.0968 | 0.0664 | 0.0578 |
| c8g.xlarge | Arm | 4 | 8 | 0.1595 | 0.0824 | 0.1051 | 0.0701 | 0.0610 |
| c7i-flex.xlarge | Intel | 4 | 8 | 0.1696 | 0.0604 | 0.1122 | 0.0746 | 0.0650 |
| c5.xlarge | Intel | 4 | 8 | 0.1700 | 0.0562 | 0.1070 | 0.0710 | 0.0620 |
| c6i.xlarge | Intel | 4 | 8 | 0.1700 | 0.0638 | 0.1125 | 0.0748 | 0.0651 |
| c7i.xlarge | Intel | 4 | 8 | 0.1785 | 0.0670 | 0.1181 | 0.0786 | 0.0684 |
| c8i.xlarge | Intel | 4 | 8 | 0.1874 | 0.0644 |  |  |  |
| c7a.xlarge | AMD | 4 | 8 | 0.2053 | 0.0753 | 0.1358 | 0.0904 | 0.0787 |
| c8a.xlarge | AMD | 4 | 8 | 0.2155 | 0.0668 |  |  |  |
| c6g.2xlarge | Arm | 8 | 16 | 0.2720 | 0.1459 | 0.1714 | 0.1175 | 0.1023 |
| c7g.2xlarge | Arm | 8 | 16 | 0.2900 | 0.1693 | 0.1911 | 0.1274 | 0.1109 |
| c6a.2xlarge | AMD | 8 | 16 | 0.3060 | 0.1207 | 0.2024 | 0.1347 | 0.1172 |
| c6gd.2xlarge | Arm | 8 | 16 | 0.3072 | 0.0307 | 0.1935 | 0.1327 | 0.1155 |
| c8g.2xlarge | Arm | 8 | 16 | 0.3190 | 0.1945 | 0.2102 | 0.1402 | 0.1220 |
| c7i-flex.2xlarge | Intel | 8 | 16 | 0.3392 | 0.1163 | 0.2243 | 0.1493 | 0.1299 |
| c5.2xlarge | Intel | 8 | 16 | 0.3400 | 0.1227 | 0.2140 | 0.1420 | 0.1240 |
| c6i.2xlarge | Intel | 8 | 16 | 0.3400 | 0.1209 | 0.2249 | 0.1497 | 0.1303 |
| c7i.2xlarge | Intel | 8 | 16 | 0.3570 | 0.1535 | 0.2362 | 0.1572 | 0.1368 |
| c8i.2xlarge | Intel | 8 | 16 | 0.3748 | 0.1522 |  |  |  |
| c7a.2xlarge | AMD | 8 | 16 | 0.4106 | 0.1584 | 0.2716 | 0.1807 | 0.1573 |
| c8a.2xlarge | AMD | 8 | 16 | 0.4311 | 0.1575 |  |  |  |

**General purpose, 4 GiB per vCPU**

| Instance | CPU | vCPU | GiB | On-Demand | Spot | 1-yr | 3-yr | 3-yr AU |
|---|---|---|---|---|---|---|---|---|
| m6g.medium | Arm | 1 | 4 | 0.0385 | 0.0121 | 0.0241 | 0.0167 | 0.0146 |
| m7g.medium | Arm | 1 | 4 | 0.0408 | 0.0233 | 0.0270 | 0.0185 | 0.0161 |
| m8g.medium | Arm | 1 | 4 | 0.0449 | 0.0152 | 0.0297 | 0.0204 | 0.0177 |
| m7a.medium | AMD | 1 | 4 | 0.0580 | 0.0150 | 0.0383 | 0.0263 | 0.0229 |
| m8a.medium | AMD | 1 | 4 | 0.0609 | 0.0144 |  |  |  |
| m6g.large | Arm | 2 | 8 | 0.0770 | 0.0353 | 0.0483 | 0.0335 | 0.0291 |
| m7g.large | Arm | 2 | 8 | 0.0816 | 0.0478 | 0.0540 | 0.0370 | 0.0322 |
| m6a.large | AMD | 2 | 8 | 0.0864 | 0.0314 | 0.0571 | 0.0392 | 0.0341 |
| m8g.large | Arm | 2 | 8 | 0.0898 | 0.0449 | 0.0594 | 0.0407 | 0.0354 |
| m7i-flex.large | Intel | 2 | 8 | 0.0958 | 0.0282 | 0.0633 | 0.0434 | 0.0378 |
| m5.large | Intel | 2 | 8 | 0.0960 | 0.0342 | 0.0600 | 0.0410 | 0.0361 |
| m6i.large | Intel | 2 | 8 | 0.0960 | 0.0311 | 0.0635 | 0.0435 | 0.0379 |
| m7i.large | Intel | 2 | 8 | 0.1008 | 0.0356 | 0.0667 | 0.0457 | 0.0398 |
| m8i.large | Intel | 2 | 8 | 0.1058 | 0.0356 |  |  |  |
| m7a.large | AMD | 2 | 8 | 0.1159 | 0.0322 | 0.0767 | 0.0526 | 0.0458 |
| m8a.large | AMD | 2 | 8 | 0.1217 | 0.0303 |  |  |  |
| m6g.xlarge | Arm | 4 | 16 | 0.1540 | 0.0695 | 0.0966 | 0.0669 | 0.0583 |
| m7g.xlarge | Arm | 4 | 16 | 0.1632 | 0.0812 | 0.1080 | 0.0740 | 0.0644 |
| m6a.xlarge | AMD | 4 | 16 | 0.1728 | 0.0656 | 0.1143 | 0.0784 | 0.0682 |
| m8g.xlarge | Arm | 4 | 16 | 0.1795 | 0.0746 | 0.1187 | 0.0814 | 0.0709 |
| m7i-flex.xlarge | Intel | 4 | 16 | 0.1915 | 0.0648 | 0.1267 | 0.0869 | 0.0756 |
| m5.xlarge | Intel | 4 | 16 | 0.1920 | 0.0474 | 0.1210 | 0.0830 | 0.0722 |
| m6i.xlarge | Intel | 4 | 16 | 0.1920 | 0.0765 | 0.1270 | 0.0871 | 0.0758 |
| m7i.xlarge | Intel | 4 | 16 | 0.2016 | 0.0725 | 0.1334 | 0.0915 | 0.0796 |
| m8i.xlarge | Intel | 4 | 16 | 0.2117 | 0.0810 |  |  |  |
| m7a.xlarge | AMD | 4 | 16 | 0.2318 | 0.0784 | 0.1534 | 0.1052 | 0.0915 |
| m8a.xlarge | AMD | 4 | 16 | 0.2434 | 0.0688 |  |  |  |
| m6g.2xlarge | Arm | 8 | 32 | 0.3080 | 0.1415 | 0.1932 | 0.1339 | 0.1165 |
| m7g.2xlarge | Arm | 8 | 32 | 0.3264 | 0.1539 | 0.2159 | 0.1481 | 0.1289 |
| m6a.2xlarge | AMD | 8 | 32 | 0.3456 | 0.1407 | 0.2286 | 0.1568 | 0.1365 |
| m8g.2xlarge | Arm | 8 | 32 | 0.3590 | 0.0921 | 0.2375 | 0.1629 | 0.1417 |
| m7i-flex.2xlarge | Intel | 8 | 32 | 0.3830 | 0.1314 | 0.2534 | 0.1738 | 0.1513 |
| m5.2xlarge | Intel | 8 | 32 | 0.3840 | 0.1161 | 0.2420 | 0.1660 | 0.1444 |
| m6i.2xlarge | Intel | 8 | 32 | 0.3840 | 0.1091 | 0.2540 | 0.1742 | 0.1516 |
| m7i.2xlarge | Intel | 8 | 32 | 0.4032 | 0.1381 | 0.2667 | 0.1829 | 0.1592 |
| m8i.2xlarge | Intel | 8 | 32 | 0.4234 | 0.1743 |  |  |  |
| m7a.2xlarge | AMD | 8 | 32 | 0.4637 | 0.1839 | 0.3067 | 0.2103 | 0.1831 |
| m8a.2xlarge | AMD | 8 | 32 | 0.4869 | 0.1576 |  |  |  |

**Memory optimized, 8 or 16 GiB per vCPU**

| Instance | CPU | vCPU | GiB | On-Demand | Spot | 1-yr | 3-yr | 3-yr AU |
|---|---|---|---|---|---|---|---|---|
| r6g.medium | Arm | 1 | 8 | 0.0504 | 0.0153 | 0.0318 | 0.0218 | 0.0189 |
| r7g.medium | Arm | 1 | 8 | 0.0536 | 0.0214 | 0.0354 | 0.0243 | 0.0212 |
| r8g.medium | Arm | 1 | 8 | 0.0589 | 0.0142 | 0.0390 | 0.0267 | 0.0232 |
| r7a.medium | AMD | 1 | 8 | 0.0761 | 0.0179 | 0.0503 | 0.0345 | 0.0300 |
| x2gd.medium | Arm | 1 | 16 | 0.0835 | 0.0129 | 0.0515 | 0.0285 | 0.0248 |
| x8g.medium | Arm | 1 | 16 | 0.0977 | 0.0200 | 0.0602 | 0.0334 | 0.0290 |
| r6g.large | Arm | 2 | 16 | 0.1008 | 0.0334 | 0.0635 | 0.0435 | 0.0379 |
| r7g.large | Arm | 2 | 16 | 0.1071 | 0.0433 | 0.0708 | 0.0486 | 0.0423 |
| r5a.large | AMD | 2 | 16 | 0.1130 | 0.0351 | 0.0710 | 0.0490 | 0.0425 |
| r6a.large | AMD | 2 | 16 | 0.1134 | 0.0392 | 0.0750 | 0.0514 | 0.0448 |
| r8g.large | Arm | 2 | 16 | 0.1178 | 0.0440 | 0.0779 | 0.0534 | 0.0465 |
| r5.large | Intel | 2 | 16 | 0.1260 | 0.0403 | 0.0790 | 0.0540 | 0.0474 |
| r7i.large | Intel | 2 | 16 | 0.1323 | 0.0427 | 0.0875 | 0.0600 | 0.0522 |
| r8i.large | Intel | 2 | 16 | 0.1389 | 0.0369 |  |  |  |
| r7a.large | AMD | 2 | 16 | 0.1522 | 0.0459 | 0.1007 | 0.0690 | 0.0601 |
| r6in.large | Intel | 2 | 16 | 0.1743 | 0.0247 | 0.1098 | 0.0706 | 0.0615 |
| x2gd.large | Arm | 2 | 32 | 0.1670 | 0.0411 | 0.1029 | 0.0570 | 0.0497 |
| x8g.large | Arm | 2 | 32 | 0.1954 | 0.0585 | 0.1204 | 0.0668 | 0.0581 |
| x8i.large | Intel | 2 | 32 | 0.2188 | 0.0478 |  |  |  |
| r6g.xlarge | Arm | 4 | 32 | 0.2016 | 0.0916 | 0.1270 | 0.0871 | 0.0758 |
| r7g.xlarge | Arm | 4 | 32 | 0.2142 | 0.0765 | 0.1417 | 0.0972 | 0.0846 |
| r5a.xlarge | AMD | 4 | 32 | 0.2260 | 0.0731 | 0.1420 | 0.0980 | 0.0850 |
| r6a.xlarge | AMD | 4 | 32 | 0.2268 | 0.0780 | 0.1500 | 0.1029 | 0.0895 |
| r8g.xlarge | Arm | 4 | 32 | 0.2356 | 0.0776 | 0.1559 | 0.1069 | 0.0930 |
| r5.xlarge | Intel | 4 | 32 | 0.2520 | 0.0666 | 0.1590 | 0.1090 | 0.0947 |
| r7i.xlarge | Intel | 4 | 32 | 0.2646 | 0.0851 | 0.1750 | 0.1200 | 0.1045 |
| r8i.xlarge | Intel | 4 | 32 | 0.2778 | 0.0751 |  |  |  |
| r7a.xlarge | AMD | 4 | 32 | 0.3043 | 0.0907 | 0.2013 | 0.1380 | 0.1201 |
| r6in.xlarge | Intel | 4 | 32 | 0.3487 | 0.0949 | 0.2197 | 0.1412 | 0.1229 |
| x2gd.xlarge | Arm | 4 | 64 | 0.3340 | 0.0932 | 0.2058 | 0.1141 | 0.0993 |
| x8g.xlarge | Arm | 4 | 64 | 0.3908 | 0.1603 | 0.2408 | 0.1335 | 0.1162 |
| x8i.xlarge | Intel | 4 | 64 | 0.4377 | 0.1048 |  |  |  |
| r6g.2xlarge | Arm | 8 | 64 | 0.4032 | 0.1310 | 0.2540 | 0.1742 | 0.1516 |
| r7g.2xlarge | Arm | 8 | 64 | 0.4284 | 0.1846 | 0.2834 | 0.1943 | 0.1691 |
| r5a.2xlarge | AMD | 8 | 64 | 0.4520 | 0.1714 | 0.2850 | 0.1950 | 0.1699 |
| r6a.2xlarge | AMD | 8 | 64 | 0.4536 | 0.1334 | 0.3001 | 0.2057 | 0.1791 |
| r8g.2xlarge | Arm | 8 | 64 | 0.4713 | 0.1280 | 0.3118 | 0.2138 | 0.1861 |
| r5.2xlarge | Intel | 8 | 64 | 0.5040 | 0.1346 | 0.3180 | 0.2180 | 0.1895 |
| r7i.2xlarge | Intel | 8 | 64 | 0.5292 | 0.1738 | 0.3501 | 0.2401 | 0.2089 |
| r8i.2xlarge | Intel | 8 | 64 | 0.5557 | 0.1874 |  |  |  |
| r7a.2xlarge | AMD | 8 | 64 | 0.6086 | 0.1446 | 0.4026 | 0.2761 | 0.2403 |
| r6in.2xlarge | Intel | 8 | 64 | 0.6973 | 0.2322 | 0.4393 | 0.2823 | 0.2457 |
| x2gd.2xlarge | Arm | 8 | 128 | 0.6680 | 0.1764 | 0.4117 | 0.2282 | 0.1986 |
| x8g.2xlarge | Arm | 8 | 128 | 0.7816 | 0.4104 | 0.4817 | 0.2670 | 0.2324 |
| x8i.2xlarge | Intel | 8 | 128 | 0.8753 | 0.2590 |  |  |  |

On c7a and m7a, and on every Graviton type, a vCPU is a whole core. On the other x86 types it is one thread of a core (AWS CPU options table).

### C2. Unit rates worked out from the families

| Family set | Term | Per vCPU-hour | Per GiB-hour | Largest fit error |
|---|---|---|---|---|
| c6a, m6a, r6a (AMD x86) | On-Demand | 0.03150 | 0.00312 | 1.8% |
| c6a, m6a, r6a (AMD x86) | 1-year reserved | 0.02084 | 0.00206 | 1.8% |
| c6a, m6a, r6a (AMD x86) | 3-year reserved | 0.01378 | 0.00149 | 0.7% |
| c7i, m7i, r7i (Intel x86) | On-Demand | 0.03675 | 0.00364 | 1.8% |
| c7i, m7i, r7i (Intel x86) | 1-year reserved | 0.02431 | 0.00241 | 1.8% |
| c7i, m7i, r7i (Intel x86) | 3-year reserved | 0.01607 | 0.00174 | 0.7% |
| c7a, m7a, r7a (AMD x86, a vCPU is a core) | On-Demand | 0.04226 | 0.00418 | 1.8% |
| c7a, m7a, r7a (AMD x86, a vCPU is a core) | 1-year reserved | 0.02796 | 0.00277 | 1.8% |
| c7a, m7a, r7a (AMD x86, a vCPU is a core) | 3-year reserved | 0.01849 | 0.00200 | 0.7% |
| c6g, m6g, r6g (Graviton2) | On-Demand | 0.02805 | 0.00277 | 1.6% |
| c6g, m6g, r6g (Graviton2) | 1-year reserved | 0.01762 | 0.00175 | 1.9% |
| c6g, m6g, r6g (Graviton2) | 3-year reserved | 0.01217 | 0.00119 | 1.3% |
| c7g, m7g, r7g (Graviton3) | On-Demand | 0.02987 | 0.00293 | 1.9% |
| c7g, m7g, r7g (Graviton3) | 1-year reserved | 0.01967 | 0.00195 | 1.8% |
| c7g, m7g, r7g (Graviton3) | 3-year reserved | 0.01304 | 0.00140 | 0.8% |
| c8g, m8g, r8g (Graviton4) | On-Demand | 0.03286 | 0.00322 | 1.9% |
| c8g, m8g, r8g (Graviton4) | 1-year reserved | 0.02164 | 0.00214 | 1.8% |
| c8g, m8g, r8g (Graviton4) | 3-year reserved | 0.01434 | 0.00154 | 0.7% |

Each fit uses nine instances: the large, xlarge and 2xlarge sizes of the three families. The same fit on Spot prices misses by 17 to 59%, so no Spot unit rate is given.

### C3. GPU instances

| Instance | GPU | Memory per GPU | GPUs | Whole instance | On-Demand per GPU | Per GB of GPU memory | Spot per GPU | 3-yr per GPU | vCPU per GPU | GiB per GPU | GPU memory as AWS lists it |
|---|---|---|---|---|---|---|---|---|---|---|---|
| g4dn.xlarge | T4 | 16 GB | 1 | 0.526 | 0.526 | 0.0329 | 0.210 | 0.227 | 4 | 16 | 16 GB |
| g6.xlarge | L4 | 24 GB | 1 | 0.805 | 0.805 | 0.0335 | 0.658 | 0.369 | 4 | 16 | 24 GB |
| g5.xlarge | A10G | 24 GB | 1 | 1.006 | 1.006 | 0.0419 | 0.791 | 0.435 | 4 | 16 | 24 GB |
| g6e.xlarge | L40S | 48 GB | 1 | 1.861 | 1.861 | 0.0388 | 1.627 | 0.804 | 4 | 32 | 48 GB |
| g7e.2xlarge | RTX PRO 6000 | 96 GB | 1 | 3.363 | 3.363 | 0.0350 | 2.748 |  | 8 | 64 | 96 GB |
| p4d.24xlarge | A100 | 40 GB | 8 | 21.958 | 2.745 | 0.0686 | 1.757 | 1.172 | 12 | 144 | 320 GB HBM2 |
| p4de.24xlarge | A100 | 80 GB | 8 | 27.447 | 3.431 | 0.0429 | 2.674 | 1.465 | 12 | 144 | 640 GB HBM2e |
| p5.4xlarge | H100 | 80 GB | 1 | 6.880 | 6.880 | 0.0860 | 4.672 | 2.972 | 16 | 256 | 80 GB HBM3 |
| p5.48xlarge | H100 | 80 GB | 8 | 55.040 | 6.880 | 0.0860 | 2.500 | 2.972 | 24 | 256 | 640 GB HBM3 |
| p5en.48xlarge | H200 | 141 GB | 8 | 63.296 | 7.912 | 0.0561 | 4.930 |  | 24 | 256 | 141 GB HBM3e |
| p6-b200.48xlarge | B200 | 180 GB | 8 | 113.933 | 14.242 | 0.0791 | 8.839 |  | 24 | 256 | 1432 GB HBM3e |
| p6-b300.48xlarge | B300 | 268 GB | 8 | 142.416 | 17.802 | 0.0664 | 8.451 |  | 24 | 512 | 2144 GB HBM3e |

- "Memory per GPU" is the figure the per-GB column divides by. AWS lists Blackwell memory in binary units: 1,432 GB across the 8 B200s, 179 GB each, and 2,144 GB across the 8 B300s, 268 GB each. Beam lists the same B300 card at 288 GB.
- The CPU and memory bundled with a GPU instance, valued at the 6a On-Demand unit rates: $1.30 of the p5.4xlarge, $0.18 of g6.xlarge, g5.xlarge and g4dn.xlarge, $0.23 of g6e.xlarge. That leaves about $5.58 for the H100, $0.63 for the L4, $0.83 for the A10G, $0.35 for the T4 and $1.64 for the L40S.
- Capacity Blocks for ML (reserved 1 to 14 days in 1-day steps, then 7-day steps to 182 days, paid upfront, no cancellation): p5.4xlarge $5.970 an hour, p5.48xlarge $47.757 an hour, in N. Virginia, Ohio and Oregon. Prices "scheduled to be updated next in January, 2027".
- AWS sells no RTX 4090.

### C4. Serverless, storage and network rates

| Item | Rate |
|---|---|
| Fargate x86 | $0.04048 per vCPU-hour, $0.004445 per GB-hour, ephemeral storage beyond 20 GB $0.000111 per GB-hour |
| Fargate Arm | $0.03238 per vCPU-hour, $0.00356 per GB-hour |
| Fargate Spot x86 | $0.01292365 per vCPU-hour, $0.00141911 per GB-hour (Arm $0.01033764 and $0.00113657) |
| Lambda x86 | $0.0000166667 per GB-second ($0.06 per GB-hour), then $0.0000150000 above 6 billion GB-seconds and $0.0000133334 above 15 billion |
| Lambda Arm | $0.0000133334 per GB-second ($0.048 per GB-hour) |
| Lambda requests | $0.20 per million |
| Lambda provisioned concurrency | $0.0000041667 per GB-second, plus $0.0000097222 while running |
| Lambda MicroVMs (June 2026) | x86 $0.0000326557 per vCPU-second and $0.0000043235 per GB-second; Arm $0.0000276944 and $0.0000036667. Snapshot storage $0.0001111111 per GB-hour |
| Lambda Managed Instances | EC2 price plus a 15% management fee (9.75% for GPU types) plus $0.20 per million requests |
| Bedrock AgentCore Runtime | x86 $0.1505 per vCPU-hour and $0.0199 per GB-hour on consumption; Arm $0.1276 and $0.0169. Committed baseline x86 $0.1176 and $0.0156 |
| AgentCore Code Interpreter and Browser | $0.0895 per vCPU-hour, $0.00945 per GB-hour |
| EBS gp3 | $0.08 per GB-month (gp2 $0.10, st1 $0.045, sc1 $0.015), snapshots $0.05 per GB-month |
| S3 Standard | $0.023 per GB-month for the first 50 TB |
| EFS Standard | $0.30 per GB-month (Infrequent Access $0.025) |
| Data out to the internet | First 100 GB a month free, then $0.09 per GB to 10 TB, $0.085 to 50 TB, $0.07 to 150 TB, $0.05 beyond |
| Public IPv4 | $0.005 per hour, in use or idle |
| CodeBuild Linux | general1.small $0.005, general1.medium $0.010, general1.large $0.020, general1.xlarge $0.0798, general1.2xlarge $0.20 per minute. Arm: small $0.0034, medium $0.007, large $0.015 |
| CodeBuild on Lambda, per second | 1 GB $0.00002, 2 GB $0.00004, 4 GB $0.00008, 8 GB $0.00016, 10 GB $0.00020. Arm is half |

### C5. Billing rules confirmed on AWS pages

1. On-Demand Linux is billed per second with a 60-second minimum.
2. A stopped instance has no instance charge. Its EBS volumes and any Elastic IP keep billing. "It can take a few minutes" to stop and to start. Hibernation is billed while stopping and stores RAM on EBS.
3. Spot: "up to 90% off", a two-minute interruption warning on a best-effort basis, prices set per instance type and Availability Zone.
4. Savings Plans: Compute Savings Plans up to 66% off (EC2, Fargate, Lambda), EC2 Instance Savings Plans up to 72% off, 1 or 3 years. Spot is not covered.
5. Burstable baselines per vCPU, the same for t3, t3a and t4g: micro 10%, small 20%, medium 20%, large 30%, xlarge 40%. Unlimited mode costs $0.05 per vCPU-hour on t3 and $0.04 on t4g.
6. Lambda: 128 MB to 10,240 MB, one vCPU at 1,769 MB, up to 6 vCPUs, timeout up to 30 minutes, free tier of 1 million requests and 400,000 GB-seconds a month.
7. Fargate: per second with a one-minute minimum. Memory range 2 to 8 GB at 1 vCPU, 4 to 16 GB at 2 vCPU, 8 to 30 GB at 4 vCPU. 20 GB of ephemeral storage included. Fargate Spot is up to 70% off with a two-minute warning. New accounts start with a quota of 6 vCPUs.
8. New accounts get $100 of credits, up to $200, for 6 months. There is no 750-hour free tier any more.
9. EC2 API version is 2016-11-15 and ECS is 2014-11-13. The AWS Customer Agreement gives "at least 12 months' prior notice before discontinuing a material functionality of a Service". SLAs: EC2 99.99% per region and 99.5% per instance, ECS and Fargate 99.99% across zones and 99.5% per task, Lambda 99.95%.

## D. On-demand platforms: rates as published

Each row is the platform's own rate with the hourly figure worked out from it. Part 1 prices two machine sizes from these rows. Quotes and page links are in Part 3, notes N3, N5, N13 and N14. Beam is in section B. AWS Fargate, Lambda, Lambda MicroVMs and AgentCore are in section C4.

| Platform | Rate as published | Per hour | Limits, plans and billing |
|---|---|---|---|
| Modal functions | $0.0000131 per core-second (a core is 2 vCPU), $0.00000222 per GiB-second | $0.0472 per core, $0.0080 per GiB | Preemptible. Choosing a region costs 1.15 to 1.75 times more. Starter plan $0 with $30 of credits, Team $250 with $100 |
| Modal sandboxes | $0.00003942 per core-second, $0.00000667 per GiB-second | $0.1419 per core, $0.0240 per GiB | Three times the function rate |
| E2B | $0.000014 per vCPU-second, $0.0000045 per GiB-second | $0.0504, $0.0162 | 1 to 8 vCPU and 1 to 8 GiB. Sessions over 1 hour need the Pro plan, $150 a month |
| Daytona | $0.0504 per vCPU-hour, $0.0162 per GiB-hour, storage $0.000108 per GiB-hour | same | A stopped sandbox pays for disk only |
| Vercel Sandbox | $0.128 per active CPU-hour, $0.0212 per GB-hour | same | Memory fixed at 2 GB per vCPU. CPU billed only when used |
| Cloudflare Containers | $0.000020 per vCPU-second when active, $0.0000025 per GiB-second, disk $0.00000007 per GB-second | $0.072, $0.009 | Up to 4 vCPU, 12 GiB and 20 GB of disk. Needs the $5-a-month Workers plan |
| Blaxel | $0.0000115 per GB-second of memory, CPU included | $0.0414 per GB | 8 GB comes with 4 cores |
| Runloop | $0.108 per CPU-hour, $0.0252 per GB-hour | same | Pro plan $250 a month |
| Together Code Sandbox | $0.0446 per vCPU-hour, $0.0149 per GiB-hour | same | |
| Morph Cloud | $0.05 per unit-hour | same | A unit is 1 vCPU, 4 GB of RAM and 16 GB of disk, charged on whichever is largest |
| Freestyle | $0.04032 per vCPU-hour, $0.0129 per GiB-hour | same | |
| Novita Agent Sandbox | $0.03528 per vCPU-hour, $0.01152 per GiB-hour | same | |
| DigitalOcean Harness Runtime | $0.044 per vCPU-hour, $0.0095 per GB-hour | same | Public preview. CPU billed only when used |
| Fly Sprites | $0.0385 per CPU-hour, $0.021875 per GB-hour | same | Bills the CPU and memory actually used |
| Northflank | $0.01667 per vCPU-hour, $0.00833 per GB-hour | same | Billed to the second |
| Railway | $0.00000772 per vCPU-second, $0.00000386 per GB-second | $0.0278, $0.0139 | Bills the CPU and memory actually used |
| Koyeb | Fixed sizes: small (1 vCPU, 1 GB) $0.0144, medium (2, 2) $0.0288, large (4, 4) $0.0576, eco-xlarge (4, 8) $0.0576 | same | Eco instances are offered in three regions. Pro plan $29 a month |
| Render | Monthly instance prices: 2 CPU with 8 GB $135, 4 CPU with 8 GB $175 | $0.185, $0.240 | Prorated to the second. Services are always on |
| Google Cloud Run, instance-based | $0.000018 per vCPU-second, $0.000002 per GiB-second | $0.0648, $0.0072 | Up to 8 vCPU and 32 GiB |
| Google Cloud Run, request-based | $0.000024 per vCPU-second, $0.0000025 per GiB-second | $0.0864, $0.0090 | Idle costs nothing |
| Azure Container Apps | $0.000024 per vCPU-second active ($0.000003 idle), $0.000003 per GiB-second | $0.0864, $0.0108 | Memory fixed at 2 GiB per vCPU, up to 4 vCPU and 8 GiB |
| Azure Container Instances | $0.0405 per vCPU-hour, $0.00445 per GB-hour | same | Spot, in preview: $0.01215 and $0.001335 |
| Oracle Container Instances | The compute shape price: E4 $0.025 per OCPU-hour and $0.0015 per GB-hour, E5 $0.03 and $0.002, A1 $0.01 and $0.0015 | same | An x86 OCPU is 2 vCPU and an A1 OCPU is 1. 15 GB of local disk. Generally available since 6 December 2022 |
| IBM Code Engine | $0.000032 per vCPU-second, $0.0000033 per GB-second | $0.1152, $0.0119 | IBM's catalog also shows a higher rate |
| DigitalOcean MicroVMs | $0.022 per vCPU-hour, $0.0085 per GiB-hour | same | Four sizes: 1 vCPU with 2 GiB, 2 with 4, 8 with 16, 16 with 32. One region. Generally available since 17 November 2026 |
| AWS App Runner | $0.064 per vCPU-hour, $0.007 per GB-hour | same | Closed to new customers |

Fly.io Machines are priced as presets. The shared vCPU rate is $0.0000008465 a second and the performance vCPU rate is $0.000012732 a second with 2 GB included. Fly's month is 720 hours.

| Fly.io preset | Memory | Per month |
|---|---|---|
| shared-cpu-1x | 1 GB | $6.70 |
| shared-cpu-2x | 2 GB | $13.39 |
| shared-cpu-2x | 4 GB | $25.40 |
| shared-cpu-4x | 8 GB | $50.80 |
| performance-1x | 2 GB | $33.00 |
| performance-2x | 4 GB | $66.00 |
| performance-2x | 8 GB | $90.01 |
| performance-4x | 8 GB | $132.01 |
| performance-4x | 16 GB | $180.03 |

- A stopped Fly machine pays $0.15 per GB-month for its root filesystem. Suspend is limited to machines of 2 GB.
- Plan fees that come on top of usage: E2B Pro $150, Modal Team $250, Runloop Pro $250, Beam Team $89, Koyeb Pro $29, Cloudflare Workers $5.
- Egress per GB: Fly.io $0.02, Cloudflare $0.025 after 1 TB, Modal $0.04, Railway $0.05, Northflank $0.06, Render and Vercel $0.15.

## E. VM providers

Full detail is in Part 3, notes N9, N12 and N16.

### E1. Hetzner (euro, excluding VAT)

| Plan | Size | Per month | Notes |
|---|---|---|---|
| CPX02 | 1 shared vCPU, 1 GB, 20 GB | €5.49 in Helsinki, €6.49 in Germany | €0.0088 an hour |
| CX23 | 2 shared vCPU, 4 GB, 40 GB | €5.99 | Closed to new orders |
| CX33 | 4 shared vCPU, 8 GB, 80 GB | €8.99 | €0.0144 an hour. Closed to new orders |
| CAX21 | Arm | €10.99 | Closed to new orders |
| CPX22 | 2 shared vCPU, 4 GB, 80 GB | €16.99 | |
| CPX32 | 4 shared vCPU, 8 GB, 160 GB | €30.49 in Helsinki, €35.99 in Germany | |
| CCX13 | 2 dedicated vCPU, 8 GB, 80 GB | €36.99 in Helsinki, €43.49 in Germany | €0.0593 an hour |
| CCX23 | 4 dedicated vCPU, 16 GB, 160 GB | €73.49 | |
| CCX33 | 8 dedicated vCPU, 32 GB, 240 GB | €117.99 | |
| CPX11, US | 2 shared vCPU, 2 GB, 40 GB | €17.99 | Ashburn and Hillsboro |
| CPX21, US | | €32.49 | |
| CPX31, US | 4 shared vCPU, 8 GB, 160 GB | €62.99 | |
| CCX13, US | 2 dedicated vCPU, 8 GB | €43.99 | |

- The CX and CAX plans have been "not available" since 26 June 2026 under a capacity restriction with no end date.
- A powered-off server is billed. SLA 99.9%.
- Prices changed on 1 April and 15 June 2026. Helsinki CPX and CCX prices were cut 15% on 10 November 2026.

### E2. DigitalOcean

| Droplet type | Size | Per month |
|---|---|---|
| Basic | 1 vCPU, 1 GiB | $6 |
| Basic | 2 vCPU, 2 GiB | $18 |
| Basic | 2 vCPU, 4 GiB | $24 |
| Basic | 4 vCPU, 8 GiB, 160 GiB | $48 |
| General Purpose | 2 vCPU, 8 GiB | $63 |
| General Purpose | 4 vCPU, 16 GiB | $126 |
| CPU-Optimized | 2 vCPU, 4 GiB | $42 |
| CPU-Optimized | 4 vCPU, 8 GiB | $84 |
| Memory-Optimized | 2 vCPU, 16 GiB | $84, $0.125 an hour |
| Memory-Optimized | 4 vCPU, 32 GiB | $168 |

Billed by the second and capped at 672 hours a month. A powered-off Droplet is billed. SLA 99.99%.

### E3. Vultr, from its plans API

Read 2 December 2026 from `https://api.vultr.com/v2/plans`. Types: vc2 is Regular Cloud Compute, vhp is High Performance, voc is Optimized (dedicated vCPUs; c is CPU, g is general, m is memory, s is storage), vx1 is the VX1 range, vcg is Cloud GPU.

| Plan | Type | vCPU | GB | Disk GB | Per hour | Per month |
|---|---|---|---|---|---|---|
| vc2-1c-1gb | vc2 | 1 | 1 | 25 | $0.0070 | $5.00 |
| vc2-1c-2gb | vc2 | 1 | 2 | 55 | $0.0140 | $10.00 |
| vc2-2c-2gb | vc2 | 2 | 2 | 65 | $0.0210 | $15.00 |
| vc2-2c-4gb | vc2 | 2 | 4 | 80 | $0.0270 | $20.00 |
| vc2-4c-8gb | vc2 | 4 | 8 | 160 | $0.0550 | $40.00 |
| vhp-1c-1gb-amd | vhp | 1 | 1 | 25 | $0.0080 | $6.00 |
| vhp-1c-1gb-intel | vhp | 1 | 1 | 25 | $0.0080 | $6.00 |
| vhp-1c-2gb-amd | vhp | 1 | 2 | 50 | $0.0160 | $12.00 |
| vhp-1c-2gb-intel | vhp | 1 | 2 | 50 | $0.0160 | $12.00 |
| vhp-2c-2gb-amd | vhp | 2 | 2 | 60 | $0.0250 | $18.00 |
| vhp-2c-2gb-intel | vhp | 2 | 2 | 60 | $0.0250 | $18.00 |
| vhp-2c-4gb-amd | vhp | 2 | 4 | 100 | $0.0330 | $24.00 |
| vhp-2c-4gb-intel | vhp | 2 | 4 | 100 | $0.0330 | $24.00 |
| vhp-4c-8gb-amd | vhp | 4 | 8 | 180 | $0.0660 | $48.00 |
| vhp-4c-8gb-intel | vhp | 4 | 8 | 180 | $0.0660 | $48.00 |
| voc-c-1c-2gb-25s-amd | voc | 1 | 2 | 25 | $0.0380 | $28.00 |
| voc-g-1c-4gb-30s-amd | voc | 1 | 4 | 30 | $0.0410 | $30.00 |
| voc-m-1c-8gb-50s-amd | voc | 1 | 8 | 50 | $0.0550 | $40.00 |
| voc-s-1c-8gb-150s-amd | voc | 1 | 8 | 150 | $0.1030 | $75.00 |
| voc-c-2c-4gb-50s-amd | voc | 2 | 4 | 50 | $0.0550 | $40.00 |
| voc-c-2c-4gb-75s-amd | voc | 2 | 4 | 75 | $0.0620 | $45.00 |
| voc-g-2c-8gb-50s-amd | voc | 2 | 8 | 50 | $0.0820 | $60.00 |
| voc-m-2c-16gb-100s-amd | voc | 2 | 16 | 100 | $0.1100 | $80.00 |
| voc-m-2c-16gb-200s-amd | voc | 2 | 16 | 200 | $0.1370 | $100.00 |
| voc-s-2c-16gb-320s-amd | voc | 2 | 16 | 320 | $0.1710 | $125.00 |
| voc-m-2c-16gb-400s-amd | voc | 2 | 16 | 400 | $0.1710 | $125.00 |
| voc-s-2c-16gb-480s-amd | voc | 2 | 16 | 480 | $0.2120 | $155.00 |
| voc-c-4c-8gb-75s-amd | voc | 4 | 8 | 75 | $0.1100 | $80.00 |
| voc-c-4c-8gb-150s-amd | voc | 4 | 8 | 150 | $0.1230 | $90.00 |
| voc-g-4c-16gb-80s-amd | voc | 4 | 16 | 80 | $0.1640 | $120.00 |
| voc-m-4c-32gb-200s-amd | voc | 4 | 32 | 200 | $0.2190 | $160.00 |
| voc-m-4c-32gb-400s-amd | voc | 4 | 32 | 400 | $0.2670 | $195.00 |
| voc-s-4c-32gb-640s-amd | voc | 4 | 32 | 640 | $0.3420 | $250.00 |
| voc-m-4c-32gb-800s-amd | voc | 4 | 32 | 800 | $0.3420 | $250.00 |
| voc-s-4c-32gb-960s-amd | voc | 4 | 32 | 960 | $0.4250 | $310.00 |
| vx1-g-2c-8g | vx1 | 2 | 8 | 1 | $0.0600 | $43.80 |
| vx1-g-2c-8g-120s | vx1 | 2 | 8 | 120 | $0.0760 | $55.48 |
| vx1-m-2c-16g | vx1 | 2 | 16 | 1 | $0.0800 | $58.40 |
| vx1-m-2c-16g-120s | vx1 | 2 | 16 | 120 | $0.0960 | $70.08 |
| vx1-g-4c-16g | vx1 | 4 | 16 | 1 | $0.1200 | $87.60 |
| vx1-g-4c-16g-240s | vx1 | 4 | 16 | 240 | $0.1530 | $111.69 |
| vx1-m-4c-32gb | vx1 | 4 | 32 | 1 | $0.1600 | $116.80 |
| vx1-m-4c-32g-240s | vx1 | 4 | 32 | 240 | $0.1930 | $140.89 |

GPU plans. The GPU model and the total GPU memory are in the plan name:

| GPU plan | vCPU | GB | GPU memory GB, all cards | Per hour | Preemptible per hour | On-demand order | Preemptible order | Locations listed |
|---|---|---|---|---|---|---|---|---|
| vcg-a16-6c-60g-16vram | 6 | 60 | 16 | $0.471 |  | yes | no | 9 |
| vcg-a16-12c-120g-32vram | 12 | 120 | 32 | $0.942 |  | yes | no | 9 |
| vcg-l40s-16c-180g-48vram | 16 | 180 | 48 | $1.671 |  | yes | no | 0 |
| vcg-a40-24c-120g-48vram | 24 | 120 | 48 | $1.712 |  | yes | no | 2 |
| vcg-a100-12c-120g-80vram | 12 | 120 | 80 | $2.397 |  | yes | no | 1 |
| vcg-l40s-32c-375g-96vram | 32 | 375 | 96 | $3.342 |  | yes | no | 0 |
| vcg-l40s-64c-750g-192vram | 64 | 750 | 192 | $6.684 |  | yes | no | 0 |
| vcg-a40-96c-480g-192vram | 96 | 480 | 192 | $6.849 |  | yes | no | 0 |
| vcg-a16-96c-960g-256vram | 96 | 960 | 256 | $7.534 |  | yes | no | 0 |
| vcg-a100-96c-960g-640vram | 96 | 960 | 640 | $19.178 |  | yes | no | 0 |
| vcg-mi355x-252c-2872g-2304vram | 252 | 2872 | 2304 | $20.72 |  | no | yes | 0 |
| vcg-h100-216c-1914gb-640vram | 216 | 1884 | 640 | $23.92 | $18.40 | no | yes | 0 |
| vcg-mi325x-252c-2872g-1536vram | 252 | 2872 | 1536 | $36.92 | $16.00 | no | yes | 0 |
| vcg-b200-248c-2826g-1536vram | 248 | 2826 | 1536 | $68.00 | $25.60 | no | yes | 0 |
| vcg-b200-248c-2826g-1536vram-roce | 248 | 2826 | 1536 | $68.00 | $25.60 | no | yes | 0 |

- A stopped instance is billed. Cloud Compute is billed up to 672 hours a month.
- The 4 vCPU, 8 GB Regular plan (vc2-4c-8gb) was orderable in 26 of 33 regions on 1 December 2026, by the per-region availability endpoint.
- "Locations listed" is the number of regions the plans API names for a GPU plan. The plans API gives a preemptible price that differs from the list price only for the whole-machine GPU plans. The machine with 640 GB of H100 memory (8 cards) is listed at $23.92 an hour, $2.99 per GPU, marked not orderable on demand, and at $18.40 preemptible, $2.30 per GPU. The report does not use these.

### E4. Akamai (Linode), from its types API

Read 2 December 2026 from `https://api.linode.com/v4/linode/types`. A blank monthly price means the API returned none.

| Type | Label | Class | vCPU | GB | GPUs | Per hour | Per month |
|---|---|---|---|---|---|---|---|
| g6-nanode-1 | Nanode 1GB | nanode | 1 | 1 |  | $0.0075 | $5.00 |
| g6-standard-1 | Linode 2GB | standard | 1 | 2 |  | $0.018 | $12.00 |
| g6-standard-2 | Linode 4GB | standard | 2 | 4 |  | $0.036 | $24.00 |
| g6-standard-4 | Linode 8GB | standard | 4 | 8 |  | $0.072 | $48.00 |
| g6-dedicated-2 | Dedicated 4GB | dedicated | 2 | 4 |  | $0.054 | $36.00 |
| g7-dedicated-4-2 | G7 Dedicated 4x2 | dedicated | 2 | 4 |  | $0.0645 | $43.00 |
| g8-dedicated-4-2 | G8 Dedicated 4x2 | dedicated | 2 | 4 |  | $0.07 |  |
| g6-dedicated-4 | Dedicated 8GB | dedicated | 4 | 8 |  | $0.108 | $72.00 |
| g8-dedicated-8-2 | G8 Dedicated 8x2 | dedicated | 2 | 8 |  | $0.11 |  |
| g7-dedicated-8-4 | G7 Dedicated 8x4 | dedicated | 4 | 8 |  | $0.129 | $86.00 |
| g8-dedicated-8-4 | G8 Dedicated 8x4 | dedicated | 4 | 8 |  | $0.14 |  |
| g8-dedicated-16-4 | G8 Dedicated 16x4 | dedicated | 4 | 16 |  | $0.21 |  |
| g7-premium-2 | Premium 4GB | premium | 2 | 4 |  | $0.0645 | $43.00 |
| g7-premium-4 | Premium 8GB | premium | 4 | 8 |  | $0.129 | $86.00 |
| g7-highmem-1 | Linode 24GB | highmem | 2 | 24 |  | $0.09 | $60.00 |
| g7-highmem-2 | Linode 48GB | highmem | 2 | 48 |  | $0.18 | $120.00 |
| g7-highmem-4 | Linode 90GB | highmem | 4 | 90 |  | $0.36 | $240.00 |
| g7-highmem-8 | Linode 150GB | highmem | 8 | 150 |  | $0.72 | $480.00 |
| g7-highmem-16 | Linode 300GB | highmem | 16 | 300 |  | $1.44 | $960.00 |
| g2-gpu-rtx4000a1-s | RTX4000 Ada x1 Small | gpu | 4 | 16 | 1 | $0.52 |  |
| g2-gpu-rtx4000a1-m | RTX4000 Ada x1 Medium | gpu | 8 | 32 | 1 | $0.67 |  |
| g2-gpu-rtx4000a1-l | RTX4000 Ada x1 Large | gpu | 16 | 64 | 1 | $0.96 |  |
| g2-gpu-rtx4000a2-s | RTX4000 Ada x2 Small | gpu | 8 | 32 | 2 | $1.05 |  |
| g2-gpu-rtx4000a2-m | RTX4000 Ada x2 Medium | gpu | 16 | 64 | 2 | $1.34 |  |
| g2-gpu-rtx4000a2-hs | RTX4000 Ada x2 Medium High Storage | gpu | 16 | 64 | 2 | $1.49 |  |
| g1-gpu-rtx6000-1 | Dedicated 32GB + RTX6000 GPU x1 | gpu | 8 | 32 | 1 | $1.50 |  |
| g2-gpu-rtx4000a1-xl | RTX4000 Ada x1 X-Large | gpu | 32 | 128 | 1 | $1.53 |  |
| g2-gpu-rtx4000a4-s | RTX4000 Ada x4 Small | gpu | 32 | 128 | 4 | $2.96 |  |
| g1-gpu-rtx6000-2 | Dedicated 64GB + RTX6000 GPU x2 | gpu | 16 | 64 | 2 | $3.00 |  |
| g2-gpu-rtx4000a4-m | RTX4000 Ada x4 Medium | gpu | 48 | 196 | 4 | $3.57 |  |
| g1-gpu-rtx6000-3 | Dedicated 96GB + RTX6000 GPU x3 | gpu | 20 | 96 | 3 | $4.50 |  |
| g1-gpu-rtx6000-4 | Dedicated 128GB + RTX6000 GPU x4 | gpu | 24 | 128 | 4 | $6.00 |  |

A powered-off Linode is billed. SLA 99.99%.

### E5. OVHcloud US

| Plan | Size | Price | Notes |
|---|---|---|---|
| VPS-1, 2026 range | 4 vCPU, 8 GB, 75 GB | $7.60 a month | Out of stock in both US datacentres on 1 December 2026 |
| VPS-1, 2027 range | 2 vCores, 4 GB, 40 GB | $5.35 a month | The replacement range |
| Public Cloud d2-8 | 4 vCores, 8 GB, 50 GB | $0.0461 an hour, or $25.53 a month | SLA 99.95% |
| Public Cloud b3-8 | | $0.0605 an hour | |
| Public Cloud c3-8 | | $0.1078 an hour | |
| Public IPv4 | | $0.00319 an hour | |
| Snapshot of a shelved instance | | $0.0123 per GB-month | A shelved instance pays only for this |

### E6. Scaleway (euro, Paris)

DEV1-L, 4 shared vCPU with 8 GiB: €0.04284 an hour, about €31 a month. PLAY2-MICRO: €0.05508 an hour, about €40. Storage and an IPv4 address are extra. Neither plan has an SLA.

### E7. Oracle Cloud, from its price list API

Read 2 December 2026 from `https://apexapps.oracle.com/pls/apex/cetools/api/v1/products/?currencyCode=USD`. An x86 OCPU is 2 vCPU. An Arm OCPU (A1, A2, A4) is 1 vCPU.

| Part number | Product | Metric | Pay As You Go price |
|---|---|---|---|
| B93298 | Compute - Standard - A1 - Memory | Gigabyte Per Hour | $0.0015, after the first 18,000 a month, which are free |
| B93297 | Compute - Standard - A1 - OCPU | OCPU Per Hour | $0.01, after the first 3,000 a month, which are free |
| B109530 | Compute - Standard - A2 Memory | Gigabytes Per Hour | $0.002 |
| B109529 | Compute - Standard - A2 OCPU | OCPU Per Hour | $0.014 |
| B93114 | Compute - Standard - E4 - Memory | Gigabyte Per Hour | $0.0015 |
| B93113 | Compute - Standard - E4 - OCPU | OCPU Per Hour | $0.025 |
| B97385 | Compute - Standard - E5 - Memory | Gigabytes Per Hour | $0.002 |
| B97384 | Compute - Standard - E5 - OCPU | OCPU Per Hour | $0.03 |
| B112146 | OCI - Compute - Standard - A4 - Memory | Gigabyte Per Hour | $0.0027 |
| B112145 | OCI - Compute - Standard - A4 - OCPU | OCPU Per Hour | $0.0138 |
| B112533 | OCI - Compute - Standard - A4 Ax - Memory | Gigabytes Per Hour | $0.0084 |
| B112532 | OCI - Compute - Standard - A4 Ax - OCPU | OCPU Per Hour | $0.019 |
| B111130 | OCI - Compute - Standard - E6 - Memory | Gigabytes Per Hour | $0.002 |
| B111129 | OCI - Compute - Standard - E6 - OCPU | OCPU Per Hour | $0.03 |
| B112531 | OCI - Compute - Standard - E6 Ax - Memory | Gigabytes Per Hour | $0.0108 |
| B112530 | OCI - Compute - Standard - E6 Ax - OCPU | OCPU Per Hour | $0.0138 |
| B88517 | Compute - Bare Metal GPU Standard - X7 | GPU Per Hour | $1.275 |
| B95909 | Compute - GPU - A10 | GPU Per Hour | $2.00 |
| B95907 | Compute - GPU - A100 - v2 | GPU Per Hour | $4.00 |
| B92740 | Compute - GPU - E3 | GPU Per Hour | $3.05 |
| B109479 | Compute - GPU - L40S | GPU Per Hour | $3.50 |
| B89734 | Compute - GPU Standard - V2 | GPU Per Hour | $2.95 |
| B88518 | Compute - Virtual Machine GPU Standard - X7 | GPU Per Hour | $1.275 |
| B110978 | OCI - Compute - GPU - B200 | GPU Per Hour | $14.00 |
| B93544 | OCI - Compute - GPU - E4 | GPU Per Hour | $3.05 |
| B110979 | OCI - Compute - GPU - GB200 | GPU Per Hour | $16.00 |
| B112140 | OCI - Compute - GPU - GB300 | GPU Per Hour | $18.00 |
| B109480 | OCI - Compute - GPU - H100T | GPU Per Hour | $10.75 |
| B110519 | OCI - Compute - GPU - H200 | GPU Per Hour | $10.00 |
| B109485 | OCI - Compute - GPU - MI300X | GPU Per Hour | $6.00 |
| B112613 | OCI - Compute - GPU - RTX PRO 6000 | GPU Per Hour | $4.50 |
| B111758 | OCI- Compute - GPU - MI355X | GPU Per Hour | $8.60 |
| B112237 | Oracle Cloud Infrastructure - Compute - GPU - B300 | GPU Per Hour | $15.00 |
| B98415 | Oracle Cloud Infrastructure - Compute - GPU - H100 | GPU Per Hour | $10.00 |
| B93455 | Outbound Data Transfer - Originating in APAC, Japan, and South America | Gigabyte Outbound Data Transfer Per Month | $0.025, after the first 10,240 a month, which are free |
| B93456 | Outbound Data Transfer - Originating in Middle East and Africa | Gigabyte Outbound Data Transfer Per Month | $0.05, after the first 10,240 a month, which are free |
| B88327 | Outbound Data Transfer - Originating in North America, Europe, and UK | Gigabyte Outbound Data Transfer Per Month | $0.0085, after the first 10,240 a month, which are free |
| B91962 | Storage - Block Volume - Performance Units | Performance Units Per Gigabyte Per Month | $0.0017 |
| B91961 | Storage - Block Volume - Storage | Gigabyte Storage Capacity Per Month | $0.0255 |

- Flex shapes set the OCPU count and the memory separately. 4 vCPU with 8 GB is $0.062 an hour on E4, $0.076 on E5 and $0.052 on A1.
- Preemptible instances cost 50% less. A stopped instance has no compute charge and pays for its boot volume.
- Block volume at the balanced performance level is $0.0425 per GB-month ($0.0255 for storage plus 10 performance units at $0.0017), so a 50 GB boot volume is $2.13 a month.
- 10 TB of egress a month is included. Beyond that it is $0.0085 per GB from North America, Europe and the UK.
- The A1 shape has a free allowance of 3,000 OCPU-hours and 18,000 GB-hours a month.
- Pay As You Go accounts start with a limit of 6 OCPUs for E5 and 16 for A1 per availability domain.

### E8. Google Cloud (us-central1, from gcloud-compute.com, not Google's own page)

| Machine type | Size | On demand | Spot |
|---|---|---|---|
| e2-standard-2 | 2 vCPU, 8 GB | $0.067 | $0.0402 |
| e2-standard-4 | 4 vCPU, 16 GB | $0.134 | |
| n4-highcpu-4 | 4 vCPU, 8 GB | $0.1531 | $0.0872 |
| e2-highmem-2 | 2 vCPU, 16 GB | $0.0904 | $0.0542 |
| e2-highmem-4 | 4 vCPU, 32 GB | $0.1808 | |
| n4-highmem-2 | 2 vCPU, 16 GB | $0.119 | $0.0678 |
| g2-standard-4 | L4, 4 vCPU, 16 GB | $0.7068 | $0.423 |
| a2-highgpu-1g | A100 40 GB | $3.6734 | |
| a2-ultragpu-1g | A100 80 GB | $5.0688 | |
| a3-highgpu-1g | H100, 26 vCPU, 234 GB | $11.0612 | $6.5876 |

Worked-out unit rates: E2 $0.0218 per vCPU-hour and $0.002925 per GiB-hour, N4 $0.0312 and $0.003538.

### E9. Azure (East US, Linux, from the retail price API)

Read 2 December 2026 from `https://prices.azure.com/api/retail/prices`. "Low Priority" is the Azure Batch rate.

| Size | vCPU | On demand | Spot | Low Priority |
|---|---|---|---|---|
| D2as v6 | 2 | $0.0908 | $0.01915 | $0.0182 |
| E2as v6 | 2 | $0.119 | $0.025097 | $0.0238 |
| F2as v6 | 2 | $0.137 | $0.02888 |  |
| D4as v6 | 4 | $0.182 | $0.038384 | $0.0363 |
| E4as v6 | 4 | $0.238 | $0.050194 | $0.0477 |
| F4as v6 | 4 | $0.273 | $0.057548 |  |
| NV6ads A10 v5 | 6 | $0.454 | $0.083899 | $0.0908 |
| NC4as T4 v3 | 4 | $0.526 | $0.180418 | $0.105 |
| NV36ads A10 v5 | 36 | $3.20 | $0.59136 | $0.64 |
| NC24ads A100 v4 | 24 | $3.673 | $0.67877 | $0.735 |
| NC40ads H100 v5 | 40 | $6.98 | $1.56003 | $1.396 |

- Burstable sizes read on 1 December 2026: B2als v2 $0.0376, B2as v2 $0.0752, B4als v2 $0.133 (Spot $0.1197, 3-year savings plan $0.060).
- NC40ads H100 v5 reservations: 1 year $45,859 for the term, about $5.235 an hour. 3 years $100,889, about $3.839 an hour. Its Spot price was $1.418336 until 30 November 2026 and $1.56003 from 1 December.
- Worked-out unit rates from D2as v6 and E2as v6: $0.0313 per vCPU-hour and $0.003525 per GiB-hour.

### E10. Amazon Lightsail

| Bundle | Per month |
|---|---|
| 2 vCPU, 1 GB | $7 |
| 2 vCPU, 2 GB | $12 |
| 2 vCPU, 4 GB | $24 |
| 2 vCPU, 8 GB | $44 |
| 4 vCPU, 16 GB, 320 GB | $84 |

Lightsail instances are burstable and are billed while stopped.

## F. GPU price lists

Per GPU-hour, on demand, read 1 and 2 December 2026. Full detail is in Part 3, notes N7, N8, N15 and N16. AWS is in section C3, Beam in section B, Oracle in E7, Azure in E9 and Google in E8.

### F1. Runpod

| GPU | Secure Cloud | Community Cloud | vCPU and memory included |
|---|---|---|---|
| B300 | $10.49 | $6.94 | |
| B200 | $8.99 | $5.98 | |
| H200 | $5.29 | $3.59 | |
| H100 SXM | $4.39 | $2.69 | 20 vCPU, 125 GB |
| H100 NVL | $3.19 | $2.59 | |
| H100 PCIe | $2.89 | $1.99 | 16 vCPU, 188 GB |
| RTX Pro 6000 | $2.69 | $1.69 | |
| A100 SXM | $2.19 | $1.39 | |
| A100 PCIe | $2.09 | $1.19 | |
| RTX 5090 | $1.39 | $0.69 | |
| L40S | $1.09 | $0.79 | |
| RTX 6000 Ada | $1.09 | $0.74 | |
| RTX 4090 | $0.89 | $0.34 | 6 vCPU, 41 GB |
| L40 | $0.82 | $0.69 | |
| A6000 | $0.69 | $0.33 | |
| L4 | $0.69 | $0.44 | 12 vCPU, 50 GB |
| A40 | $0.59 | $0.35 | |
| RTX 3090 | $0.50 | $0.22 | |
| A5000 | $0.27 | $0.16 | |

Runpod Serverless: H100 PRO $5.89 an hour, RTX 4090 PRO $1.34, the 24 GB tier (L4, A5000 or 3090) $0.75, 80 GB A100 $2.99. Pods are billed by the second. A stopped pod pays $0.20 per GB-month for its volume.

### F2. Lambda

| GPU | Per GPU-hour | Notes |
|---|---|---|
| B200 | $7.69 to $7.99 | |
| H100 SXM | $4.59 in a machine of 8, $4.89 as a single | |
| H100 PCIe | $3.79 | 26 vCPU, 225 GiB |
| GH200 | $2.59 | |
| A100 80 GB | $3.19 | Machines of 8 |
| A100 40 GB | $1.99 | |
| A10 | $1.29 | 30 vCPU, 226 GiB |
| A6000 | $1.09 | |
| V100 | $0.79 | Machines of 8 |
| Quadro RTX 6000 | $0.69 | |

Billed in one-minute steps. An instance cannot be stopped, only terminated.

### F3. Hyperstack

| GPU | On demand | Spot |
|---|---|---|
| B300 | $10.00 | |
| B200 | $7.00 | |
| H200 | $5.00 | |
| H100 SXM | $3.84 | |
| H100 NVLink | $2.80 | |
| H100 | $2.70 | $2.00 |
| RTX Pro 6000 SE | $2.10 | |
| A100 SXM | $1.75 | |
| A100 NVLink | $1.45 | |
| A100 | $1.40 | $1.08 |
| L40 | $1.00 | |
| A6000 | $0.50 | $0.40 |
| A4000 | $0.15 | |

The H100 comes with up to 28 vCPU and 180 GB. Reserved H100 pricing starts at $1.75. Billed by the minute. A stopped VM is billed in full and a hibernated one pays for disk and address only.

### F4. Other single lists

| Provider | Prices per GPU-hour |
|---|---|
| Nebius | B300 $9.50, B200 $8.50, H200 $5.40, H100 $4.50 (16 vCPU, 200 GB, preemptible from $0.79), RTX PRO 6000 $1.80, L40S from $1.55 |
| DigitalOcean GPU Droplets | H200 $4.47, H100 $4.41 (20 vCPU, 240 GiB, 12-month reserved $3.26), MI325X $3.80, MI300X $2.59, RTX 6000 Ada $1.57, L40S $1.57, RTX 4000 Ada $0.76 |
| Koyeb | B200 $5.50, H200 $3.00, H100 $2.50 (15 vCPU, 180 GB), RTX PRO 6000 $2.20, A100 SXM $2.15, A100 $1.60, L40S $1.20, A6000 $0.75, L4 $0.70 (15 vCPU, 44 GB), RTX 4000 SFF Ada $0.50 |
| Thunder Compute | H100 $3.20 (4 vCPU included, more at $0.04 each), A100 80 GB $1.09, L40 $0.79, A6000 $0.35 |
| Northflank | B200 $5.87, H200 $3.14, RTX PRO 6000 $3.00, H100 $2.74 (sold 8 per container), A100 80 GB $1.76, A100 40 GB $1.42, L4 $0.80 |
| Daytona, preemptible | B300 $5.17, B200 $4.30, MI355X $3.56, H200 $2.87, H100 $2.47, RTX PRO 6000 $1.95, L40S $1.14, RTX 5090 $0.74, RTX 4090 $0.57 |
| Oracle | B300 $15, B200 $14, H100 $10, H200 $10, RTX PRO 6000 $4.50, A100 $4.00, L40S $3.50, A10 $2.00 |
| Vultr | A16 $0.471, L40S $1.671 (16 vCPU, 180 GB), A40 $1.712, A100 80 GB $2.397. The full list is in E3 |
| Akamai (Linode) | RTX 4000 Ada from $0.52 (4 vCPU, 16 GB), Quadro RTX 6000 $1.50. The full list is in E4 |

Modal prices the GPU alone, by the second:

| GPU | Per second | Per hour |
|---|---|---|
| B300 | $0.001972 | $7.10 |
| B200 | $0.001736 | $6.25 |
| H200 | $0.001261 | $4.54 |
| H100 | $0.001097 | $3.95 |
| RTX PRO 6000 | $0.000842 | $3.03 |
| A100 80 GB | $0.000694 | $2.50 |
| A100 40 GB | $0.000583 | $2.10 |
| L40S | $0.000542 | $1.95 |
| A10 | $0.000306 | $1.10 |
| L4 | $0.000222 | $0.80 |
| T4 | $0.000164 | $0.59 |

### F5. Single H100 and RTX 4090 figures from other providers

| Provider | H100 | RTX 4090 or 24 GB card | Notes |
|---|---|---|---|
| Vast.ai | 1 December: 8 single-GPU offers from $1.736 to $3.877, median about $2.34, interruptible about $1.70. 2 December, verified hosts only: 3 offers from $1.74, median $2.34 | 1 December: 64 offers from $0.069 to $0.614, median about $0.457, interruptible about $0.389. 2 December, verified hosts only: from $0.384, median about $0.53 | Marketplace. Each figure is one snapshot of its public offers API |
| TensorDock | From $2.25 | From $0.35 | Marketplace |
| Salad | | $0.16 to $0.44 | Lower prices can be preempted |
| Verda | $5.508, spot $2.754 | | Formerly DataCrunch |
| CoreWeave | $64.56 for the 8-GPU instance, $8.07 per GPU, spot $2.78 | | |
| Crusoe | $4.50 from 1 December 2026, $3.90 before | | Machines of 8 only |
| Together AI | $3.99, preemptible $2.00 | | 8 GPUs at a time |
| Scaleway | €2.87 | L4 €0.79 | |
| Paperspace | $5.95 | | |
| Voltage Park | From $1.99 | | On-demand tiers say "Contact for pricing" |
| Cerebrium | $0.000944 a second, $3.40 an hour | A10 $1.10, L4 $0.80 | CPU $0.00000655 per vCPU-second and memory $0.00000222 per GB-second on top |
| Baseten | $6.50 | L4 $0.85, A10G $1.21 | Serverless |
| Replicate | $5.49 | | Serverless |
| fal | $4.50, "as low as" $2.49 | | Serverless |
| Lightning AI | $5.45 | L4 $0.79 | |
| Hugging Face Endpoints | $10 | | |
| getdeploying.com medians | $3.91 across 46 providers | $0.47 | A price aggregator |

## G. CI/CD runners

Per minute for a Linux x64 runner. Detail is in Part 3, note N4.

| Service | 2 vCPU | 4 vCPU | Notes |
|---|---|---|---|
| RunsOn, on AWS Spot in your own account | $0.0007 | $0.0013 | Plus a licence from €300 a year |
| Ubicloud | $0.00125 | $0.0025 | Premium $0.002 and $0.004 |
| Namespace | $0.002 | $0.004 | Prepaid inside a $100-a-month plan. Overage $0.003 and $0.006 |
| Beam | $0.003 (8 GiB) | $0.006 (16 GiB) | $0.28 an hour for 4 vCPU with 8 GiB |
| Morph Cloud | | $0.0042 | The medium runner is 5 units an hour at $0.05 a unit |
| Blacksmith | $0.004 | not printed | |
| WarpBuild | $0.004 | $0.008 | |
| AWS CodeBuild | $0.005 | $0.010 | Rounded up to the minute |
| GitHub Actions | $0.006 | $0.012 | The 4-core runner has 16 GB. Arm 4-core is $0.008. Each job is rounded up to a minute |
| CircleCI | $0.006 | $0.012 | $0.0006 a credit |
| Depot | $0.006 | $0.012 | |
| Buildkite hosted agents | $0.008 | $0.016 | |
| GitLab.com | $0.010 | $0.020 | $10 per 1,000 compute minutes, cost factor 2 at 4 vCPU |
| Bitbucket Pipelines | $0.010 | $0.020 | |

BuildJet has shut down. GitHub's $0.002-a-minute fee for self-hosted runners is postponed with no new date.

## H. API stability evidence

What each provider's own pages said about its API, its notice period, its SLA and its record. The quotes and links are in Part 3: note N11 for usage-billed platforms, N12 for VM clouds, N13 and N14 for on-demand products, N15 for GPU providers.

### H1. Established clouds

| Provider | API | Notice before a change | Changes in the last 12 months | SLA | Record |
|---|---|---|---|---|---|
| AWS | EC2 version 2016-11-15, ECS 2014-11-13 | At least 12 months before discontinuing a material functionality (Customer Agreement). Lambda runtimes get at least 180 days | None found to the compute API version | EC2 99.99% per region, 99.5% per instance. Fargate 99.99% across zones. Lambda 99.95% | Fargate since 2017, Lambda since 2015 |
| Oracle Cloud | Core Services API version 20160918 | 12 months, in writing, before removing or changing an API | No API change. SDK and CLI shipped renames and removals marked breaking | Not verified, the page returned 403 | Container Instances since December 2022 |
| Azure | Dated API versions | Versions kept at least 3 years | | Container Instances 99.9%, Container Apps 99.95% | Container Instances since 2018 |
| Google Cloud Run | | 12 months, in Google's terms | | 99.95% | Since 2019 |
| DigitalOcean | v2, out of beta since 2015 | 1 to 6 months | No endpoint removed | Droplets 99.99%, GPU Droplets 99%, MicroVMs none | MicroVMs generally available 17 November 2026 in one region |
| Vultr | v2, generally available since 2021 | None written for v2. 6 months was stated for v1 | None in the API changelog | Not verified, the page returned 403 | Private company. Orderable in 26 of 33 regions |
| Akamai (Linode) | v4 | None written | | 99.99% | |
| OVHcloud | OVH API v1, and OpenStack | Routes carry a deprecation and a deletion date. Observed notice 3 to 6 months | Two price rises in 2026 | 99.95% for d2 | About 25 host incidents in US East in 90 days, the longest about 93 hours |
| Hetzner | v1 | No notice period. Observed 1 to 12 months | Several removals: the datacenter field, Datacenter endpoints, EC2 metadata routes, the deprecated field | 99.9% | CX and CAX closed to new orders since 26 June 2026 |
| Scaleway | Versioned in the URL path | No period given | | None on DEV1 and PLAY2 | Pages returned 403 to automated reading |

### H2. Usage-billed platforms

| Platform | Interface | What changed or happened in 2026 | SLA |
|---|---|---|---|
| Beam | SDK for VMs, REST for the rest | See section B | None found |
| Modal | SDK only | Breaking releases from 1.3 to 1.7 | None |
| E2B | REST and SDK 2.x | Several breaking changes. Access tokens were retired on about 40 days of notice | Enterprise contracts only |
| Daytona | REST and 5 SDKs, v0 and v2 side by side | Went closed source on 11 June 2026. On 28 November 2026 an outside party reached three hosts and sandbox environment variables of about 600 organisations | 99.95%, credits from Tier 4 |
| Vercel Sandbox | SDK | Generally available since 30 January 2026. Four major SDK versions in the year | |
| Cloudflare Containers | Workers API | Generally available since 13 April 2026. No minimum notice in its API policy | Not named in Cloudflare's SLA |
| Fly.io Machines | REST v1 | GPU Machines unavailable after 1 August 2026. Terraform provider archived 1 March 2024 | 99.9% on the Enterprise plan only, from $2,500 a month |
| Koyeb | REST v1 | Mistral AI agreed to buy it on 17 February 2026. Scale-to-zero and Light Sleep are in public preview | Scale plan 99.9%, Enterprise 99.99% |
| Northflank | REST | On 30 October 2026 an attacker ran code through its API and took secrets from 1.5% of teams. All API tokens were revoked | |
| Railway | | On 20 October 2026 an attacker decrypted customer variables in at most 1.85% of workspaces. 49 incidents on its status page from 3 September to 2 December | |
| Render | REST | Sandboxes are in public beta | |

### H3. GPU providers

| Provider | API | What changed in 2026 | When stopped | SLA | Company |
|---|---|---|---|---|---|
| Runpod | REST v2 | REST v1 retired 15 November 2026 on 89 days of notice. GraphQL goes in early 2027. SDK 2.0 was a breaking release | Volume storage only, $0.20 per GB-month | 99.99%, enterprise contracts only | Founded 2022. Two regions were down for about a day each in early November 2026 |
| Lambda | REST v1, OpenAPI 1.10.0 | Nothing removed | Cannot stop. Terminate and keep a filesystem | None published | Founded 2012 |
| Hyperstack | REST v1 | Three endpoints removed or changed | Full price. Hibernated: disk and address only | 99.5% | Billed by the minute |
| Thunder Compute | REST v1 | Rates can change without notice | No stop. Snapshot, then delete | None | About 10 people |
| Vast.ai | API v0 | | | None | Marketplace |
| TensorDock | API v2 | | | None | Bought by Voltage Park in 2025 |
| Nebius | REST and gRPC, parts still alpha | A CLI command group removed on a week of notice | Disks only | 99.5% per VM | Listed on Nasdaq (NBIS) |
| Crusoe | REST v1 | H100 price rose from $3.90 to $4.50 on 1 December 2026 | | Not verified | 90 days of written notice. H100 in machines of 8 only |
| Together AI | | | | | H100 sold 8 at a time |
| CoreWeave | Kubernetes API | Terms can change without notice | | 99.9% and 99% | |
| DigitalOcean GPU Droplets | v2 | No endpoint removed | Full price until destroyed | 99% | 5-minute minimum |
| Salad | REST, spec 0.9.0-alpha | No changelog | | None | |

## I. Chart data

The report's chart is titled "Beam on demand costs less than a 3-year AWS reservation below 176 hours a month". It plots the monthly cost of a 4 vCPU, 8 GiB machine against the hours it runs, compute only, over a 730-hour month. Each line is a fixed monthly charge plus an hourly rate.

| Line | Fixed per month | Per hour | Cost at 730 hours |
|---|---|---|---|
| Beam Performance | $0 | $0.28 | $204.40 |
| AWS On-Demand, c6a.xlarge | $0 | $0.153 | $111.69 |
| Beam Shared | $0 | $0.088 | $64.24 |
| Oracle E5 Flex | $0 | $0.076 | $55.48 |
| AWS 3-year reserved, c6a.xlarge | $49.17 | $0 | $49.17 |
| Vultr flat plan | $40.00 | $0 | $40.00 |
| Beam Spot | $0 | $0.036 | $26.28 |

| Crossing | Hours a month |
|---|---|
| Beam Performance reaches the Vultr flat plan | 143 |
| Beam Performance reaches the AWS 3-year reservation | 176 |
| Beam Performance reaches AWS On-Demand left running all month | 399 |
| Beam Shared reaches the Vultr flat plan | 455 |
| Oracle E5 reaches the Vultr flat plan | 526 |
| Beam Spot reaches the Vultr flat plan | never, $26.28 at 730 hours |

The chart labels 176, 399 and 526. AWS Spot for this size was $0.0474 an hour (m5.xlarge), $34.60 for the month.

## J. Working notes

- **The live report.** Part 1 is an export of a Claude Docs document. Edit that document through the Claude Docs connector, not by publishing files. Its address is in the header of this file. At export it was at revision 54.
- **Review.** An independent reviewer read the first full draft on 1 December 2026 and re-checked ten figures against live pages. Its corrections are in Part 1: the AWS Spot discount range, the Freestyle and Morph figures, Beam's conflicting RTX 4090 prices, the 1-year reserved row and the note on what a vCPU is.
- **Availability.** The first draft used OVHcloud's $7.60 VPS as the flat plan. It was out of stock on 1 December 2026 and Hetzner's €8.99 CX33 was closed to new orders, so the flat-plan line in the chart is Vultr at $40.
- **Generated tables.** The tables in sections C1 to C3, E3, E4, E7 and E9 were generated from the downloaded price files, not typed. The downloads were in a temporary session folder and are not kept.
- **Pages that refuse automated reading.** Oracle's pricing and SLA pages and Vultr's pricing and SLA pages return 403. They were left unread, and the figures that depend on them are listed as not verified in section A. Scaleway's site returns 403 too. One research pass on 1 December read it with curl, marked [curl] in note N12, and the pass on 2 December left it unverified.
- **Open.** No provider has been chosen. Before committing to Oracle, confirm in an account that the E5 shape has capacity in the region wanted, what uptime Oracle commits to, and that Container Instances carry no surcharge.

# Part 3: research notes as returned

These are the notes the research passes handed back on 1 and 2 December 2026, in the order they arrived. They are kept whole for their quotes and source links and were not edited, apart from heading levels. Figures that the report corrected later still appear here as first read. "NV" and "NOT VERIFIED" mark what a note could not confirm.

## N1. Beam pricing page

*A read of beam.cloud/pricing. Returned 1 December 2026.*

1. PRICES (with units, as shown)

Header: "Sandboxes from $0.06/hr", "VMs from $0.06/hr", "H100s from $3.44/hr". "Performance tier. Sandbox and VM prices are for 1 vCPU and 1 GiB of RAM."

CPU pricing tiers (per 4 vCPU · 8 GiB VM total, then per-unit):
- Spot: $0.036/hr for a 4 vCPU · 8 GiB VM. Per 1 vCPU: $0.0063/hr. Per 1 GiB RAM: $0.00135/hr. Runs on spare capacity, may be interrupted.
- Shared: $0.088/hr for a 4 vCPU · 8 GiB VM. Per 1 vCPU: $0.011/hr. Per 1 GiB RAM: $0.0055/hr. Not interrupted, up to 8 vCPU / 16 GiB.
- Performance: $0.28/hr for a 4 vCPU · 8 GiB VM. Per 1 vCPU: $0.05/hr. Per 1 GiB RAM: $0.01/hr. No CPU sharing, not interrupted.
- "New accounts default to Performance."

Virtual Machines: Per vCPU $0.05 and per GiB RAM $0.01 (Performance). Compute rate "$0.06/hr" ("$0.0000167/sec") for 1 vCPU / 1 GiB. Storage "Not billed yet".

Serverless GPU tasks (per hour / per second columns): RTX 4090 PCIE, 24 GB VRAM: $0.69/hr. RTX 5090 PCIE, 32 GB VRAM: $1.09/hr. The page has an "With committed spend" book-a-call link beside the 4090 row.
Serverless CPU and memory (CPU-only workloads):
- Spot: vCPU $0.05/hr per vCPU; RAM $0.01/hr per GiB.
- Shared/Performance tiers: the page lists "SpotSharedPerformance" as the tier selector.
- CPU and memory attached to a GPU (same on every tier): vCPU $0.18972/hr per vCPU; RAM $0.0198/hr per GiB.

Sandboxes (per hour / per second): vCPU $0.05/hr per vCPU; RAM $0.01/hr per GiB (tier selector Spot/Shared/Performance, with Performance as the listed default for the examples). "Pay by the millisecond, only when the sandbox is running."

On-demand GPU machines (priced per GPU per hour, including vCPU, RAM and NVMe drives):
- B200, 180 GB VRAM, 8x machine: from $11.00/GPU/hr
- H200, 141 GB VRAM, 8x machine: from $4.79/GPU/hr
- H100, 80 GB VRAM, 1x machine: from $3.44/GPU/hr (also shown as "$3.44/GPU/hr now" in the chart)
- B300, 288 GB VRAM, 1x machine, spot: from $3.21/GPU/hr
- V100 32GB, 32 GB VRAM, 1x machine: from $2.57/GPU/hr
- V100, 1x machine: from $2.57/GPU/hr
- GH200, 96 GB VRAM, 1x machine: last $2.52/GPU/hr
- RTX PRO 6000, 96 GB VRAM, 1x machine: from $2.41/GPU/hr
- A40, 48 GB VRAM, 1x machine: from $2.05/GPU/hr
- A10, 1x machine: from $1.71/GPU/hr
- A5000, 24 GB VRAM, 1x machine: from $1.56/GPU/hr
- A100 80GB, 80 GB VRAM, 8x machine: from $1.49/GPU/hr
- A10, 24 GB VRAM, 1x machine: from $1.42/GPU/hr
- A6000, 48 GB VRAM, 1x machine: from $1.20/GPU/hr
- L40S, 48 GB VRAM, 1x machine: from $1.08/GPU/hr
- L4, 24 GB VRAM: last $1.05/GPU/hr
- A100 40GB, 40 GB VRAM, 1x machine, spot: from $1.03/GPU/hr
- L40, 48 GB VRAM, 1x machine: from $0.98/GPU/hr
- RTX 4000 Ada, 20 GB VRAM, 1x machine: last $0.87/GPU/hr
- RTX 6000 Ada, 48 GB VRAM, 1x machine: from $0.81/GPU/hr
- RTX 5090, 32 GB VRAM: last $0.77/GPU/hr
- RTX 6000, 24 GB VRAM, 1x machine: from $0.76/GPU/hr
- RTX 4090, 24 GB VRAM, 1x machine: from $0.66/GPU/hr
- A4000, 16 GB VRAM, 1x machine: from $0.17/GPU/hr

Clusters (reserved monthly or yearly, multi-node, InfiniBand): H100 SXM, H200 SXM, B200 SXM, B300 SXM (8 GPU nodes each). Every row says "Contact us". No prices.

Storage: "Storage is not billed yet. Planned pricing is based on data stored, with no free allowance." Planned: "Data stored ... $0.0001 per GB-hour". "1 GB = 1 billion bytes."

Bring your own cloud (management fee, billed by Beam; compute billed to your cloud account): vCPU $0.019/hr per vCPU; RAM $0.009/hr per GB; Egress & bandwidth: Free.

Cost examples on the page: an RTX 4090 endpoint with 2 physical cores (4 vCPU) and 16 GiB RAM at $1.77/hr; 8 hours on an H100 at $27.52; a 2 vCPU / 8 GiB sandbox on Performance at $0.18/hr ($0.00005 per second); a g5.2xlarge on AWS at $0.44/hr in Beam fees; a VM at 160 hrs/mo at $9.60/mo; the cost calculator at 2 vCPU / 8 GiB / 160 hrs at $28.80/mo.

2. PLANS
- Developer: "$20/month", "$20 in credits each month". Seats: 1. Concurrent vCPUs: 30. Concurrent GPUs: 5. Log retention: 30 days. Support: community support.
- Team: "$89" "Per month, plus usage". Seats: 3 included, $25 per additional seat. Concurrent vCPUs: 1,000. Concurrent GPUs: 50. Log retention: 30 days. Support: live chat.
- Growth: "Contact Us". Seats: unlimited. Concurrent vCPUs: Custom. Concurrent GPUs: Custom. Log retention: 1 year. Support: private Slack channel.
- Shared to all: unlimited apps, unlimited storage volumes, unlimited custom images, unlimited requests, log export and bandwidth included.
- Footnote: "Purchased credits don't expire." "Running more than $10K/mo? Volume discounts are available."
- The compliance rows (SOC2, HIPAA) are flattened in the text, so which plan gets which is not clear from the extracted text.

3. PHRASE CHECK
- "Member prices": NO.
- "Sandbox" with "2 vCPU · 8 GiB": NO for that exact form. The page has "A 2 vCPU / 8 GiB sandbox on Performance costs **$0.18/hr**" (slash, not middle dot).
- "Virtual Machine": YES, as a substring. Heading "Virtual Machines" and footer link "Virtual Machines". Exact singular "Virtual Machine" is not standalone.
- "CI/CD Runner": NO.
- "Smallest VM": NO.
- "Task Queue": YES, as a substring. Footer link "[Task Queues](/task-queues)" (plural).
- "Endpoint": YES, lowercase only. "An endpoint on an RTX 4090 with 2 physical cores (4 vCPU)..." No capitalized "Endpoint" appears.
- "Function": NO capitalized form. Lowercase "CPU functions" appears in "For VMs, sandboxes and CPU functions."
- "No egress fees": NO. The page says "Egress & bandwidth ... Free" and "No. There are no egress or bandwidth fees on any plan."
- "billed by the second and stops when a VM is paused": NO. The closest text is "Billed per second while running, with no compute charges while stopped."

4. CORE vs vCPU AND BILLING GRANULARITY
- The page does not define "core" directly. The one example says "2 physical cores (4 vCPU)", which implies 1 physical core = 2 vCPU. Pricing is per vCPU, not per physical core.
- Billing granularity: Serverless: "Compute is billed by the millisecond while your code is running." Sandboxes: "Pay by the millisecond, only when the sandbox is running." VMs: "Billed per second while running, with no compute charges while stopped." Rates are also shown per second (for example $0.0000167/sec for a VM). BYOC granularity is not stated. Storage is planned per GB-hour.

Final URL read: https://www.beam.cloud/pricing

## N2. Beam home page and tiers

*A follow-up read of the Beam home page and the tier terms. Returned 1 December 2026.*

CORRECTION TO MY FIRST REPORT: my phrase check covered /pricing only. The home page contains phrases I reported as absent from /pricing: "Member prices", "Compute is billed by the second and stops when a VM is paused. No egress fees." Those are on the home page, not on /pricing.

PART 1: CPU TIERS (/pricing)
- Products: The page says "For VMs, sandboxes and CPU functions. Select a tier to see its prices across the page." VMs and sandboxes each show a "CPU pricing tier" selector (Spot / Shared / Performance). Serverless CPU-only has the selector "SpotSharedPerformance". Serverless CPU attached to a GPU is "same on every tier". Endpoints are priced only through the GPU-attached example, so no tier applies to them. Task queues are not mentioned in the tier text.
- Limits: Spot: "May be interrupted. Restart interrupted VMs manually." Shared: "Shared vCPUs. Not interrupted. Up to 8 vCPU / 16 GiB." Performance: "No CPU sharing. Not interrupted." The page gives no max vCPU or RAM for Spot or Performance.
- Choice and default: "You choose a tier for each workload. New accounts default to Performance." The page says nothing more about how to choose.

PART 2: SPOT
- The page gives no interruption frequency and no notice period. It says only "May be interrupted."
- It does not say whether the Spot price changes over time. Spot rates are shown as fixed values (for example $0.036/hr for a 4 vCPU · 8 GiB VM). No Spot price history is shown.

PART 3: ON-DEMAND GPU MACHINES
- "from" and "last": the page does not define either word. Most rows read "from $X/GPU/hr". Four rows read "last $X/GPU/hr" (L4, RTX 4000 Ada, RTX 5090, GH200). The page does not say whether prices float or how they are set. It does not describe a marketplace.
- H100: "$3.44/GPU/hr now" is shown. A chart has 24h / 7d / 30d buttons and time labels "-6h -12h -18h -24h now". The chart's data points are not in the extracted text.
- 1x H100 row: "H100 80 GB VRAM · 1x machine". No vCPU, RAM or disk count is given in that row. The section says generally: "Whole machines... Includes vCPU, RAM, and NVMe drives."
- 1x RTX 4090 row: "RTX 4090 24 GB VRAM · 1x machine · from $0.66/GPU/hr". No vCPU, RAM or disk count is given.
- Minimum billing period: not stated.
- Price-history chart for H100: yes, as described above.

PART 4: SERVERLESS GPU ATTACHED CPU/RAM
Confirmed. The page lists "CPU and memory · attached to a GPU · same on every tier", with "vCPU ... $0.18972/hr · per vCPU" and "RAM ... $0.0198/hr · per GiB". The page writes the units as "/hr · per GiB", not "per GiB-hour". The example reads: "An endpoint on an RTX 4090 with 2 physical cores (4 vCPU) and 16 GiB RAM costs **$1.77/hr** ($0.69 GPU + $0.76 CPU + $0.32 RAM, at the GPU-attached rates above)." The components add to the total. The page shows $0.76 and $0.32 rounded.

PART 5: FAQ (one line each, /pricing)
- Egress: "No. There are no egress or bandwidth fees on any plan."
- Idle billing / 24/7: apps spin down after each request by default; you can set how long they stay active; keeping servers running 24/7 is supported.
- Stopped VMs: the FAQ does not cover them. The VM section says "no compute charges while stopped". Planned storage billing covers retained disk "including while compute is stopped".
- Cold starts: no charge for spinning up a server or loading the container image; only the time to load application code is charged.
- Minimum charges: none stated in the FAQ or elsewhere on /pricing. The Developer "$20 in credits" is credits, not a stated minimum.

HOME PAGE (https://www.beam.cloud/) PRICE LIST: YES, a price list is present.
- "Member prices" is present as a heading above the list.
- "Compute is billed by the second and stops when a VM is paused. No egress fees." is present.
- Items, as shown:
  - Sandbox "2 vCPU · 8 GiB": See pricing (/sandbox)
  - Virtual Machine new "4 vCPU · 8 GiB · 50 GiB disk": See pricing (/virtual-machines)
  - CI/CD Runner new "4 vCPU · 8 GiB runner": See pricing (/use-cases/github-actions)
  - Serverless RTX 4090: $0.69/hr (/serverless-gpu)
  - On-demand 1x H100, per GPU: $3.44/hr (/serverless-gpu)
  - Function "1 vCPU · 1 GiB": See pricing (https://docs.beam.cloud/v2/function/running-functions)
  - Endpoint "2 vCPU · 2 GiB": See pricing (/inference)
  - Task Queue "2 vCPU · 4 GiB worker": See pricing (/task-queues)
  - Storage "Planned · per used GB": $0.0001/hr (/pricing#storage)
  - Smallest VM "1 vCPU · 1 GiB · 50 GiB disk": See pricing (/virtual-machines)
- Other home-page prices: hardware list "1x rtx 4090 $0.66/gpu/hr", "1x l40s $1.08/gpu/hr", "8x a100 $1.49/gpu/hr", "1x h100 $3.44/gpu/hr", "8x b200 $11.00/gpu/hr". Also "endpoint → rtx 4090 · $0.69/hr" and "Whole GPU machines from $0.17 per GPU-hour".
- Inconsistencies to note: RTX 4090 is $0.66/gpu/hr on the home hardware list but $0.69/hr for serverless. Storage is "$0.0001/hr" on the home page and "$0.0001 per GB-hour" on /pricing.
- All "See pricing" entries carry no numbers in the text. The numbers for VM, CI/CD runner, Function, Endpoint and Task Queue are on linked pages I did not fetch: /virtual-machines, /use-cases/github-actions, https://docs.beam.cloud/v2/function/running-functions, /inference, /task-queues.
- VM and CI/CD pages linked from the home page: /virtual-machines (Virtual Machine, Smallest VM) and /use-cases/github-actions (CI/CD Runner).

Final URLs read: https://www.beam.cloud/pricing (earlier) and https://www.beam.cloud/ (now).

## N3. Sandbox platforms

*Prices of sandbox and code-execution platforms. Returned 1 December 2026.*

Every figure below comes from a page I opened today with WebFetch. The fetch tool limits verbatim quotes to about 125 characters, so long lines are quoted only in part.

---

### 1. Beam Cloud (additions to beam.cloud/pricing)
**Opened:** beam.cloud/virtual-machines, /sandbox, /use-cases/github-actions, /serverless-gpu, /task-queues, /inference; docs.beam.cloud/v2/resources/pricing-and-billing.md, /v2/compute/capacity-tiers.md, /v2/vm/storage.md, /v2/vm/lifecycle.md, /v2/sandbox/overview.md, /v2/vm/github-runners.md, llms.txt.

I also opened www.beam.cloud/pricing.md, but only to answer the VM, CI, egress, storage and plan questions.

| item | rate as printed | unit |
|---|---|---|
| CI runner `beam-2vcpu-ubuntu-2404` (2 vCPU / 8 GiB / 50 GiB) | $0.003 | USD/min |
| CI runner `beam-4vcpu-ubuntu-2404` (4 vCPU / 16 GiB / 50 GiB) | $0.006 | USD/min |
| CI runner 8 vCPU / 32 GiB / 50 GiB | $0.012 | USD/min |
| CI runner 16 vCPU / 64 GiB / 50 GiB | $0.024 | USD/min |
| CI runner 32 vCPU / 128 GiB / 50 GiB | $0.048 | USD/min |
| "CI/CD Runner" "4 vCPU · 8 GiB runner" (pricing.md) | $0.28 | /hr |
| Smallest VM: 1 vCPU, 1 GiB, 50 GiB root disk (pricing.md) | $0.06 | /hr |
| Serverless GPU RTX 4090 (24 GB) | $0.000192 (=$0.69/hr) | per second |
| Serverless GPU RTX 5090 (32 GB), needs a committed-spend agreement | $0.000303 (=$1.09/hr) | per second |
| CPU billed alongside a serverless GPU | "$0.000105 per core" (=$0.379/core-hr) | per second |
| Memory billed alongside a serverless GPU | "$0.0000055 per GiB" (=$0.0198/GiB-hr) | per second |
| On-demand RTX 4090 machine (8 vCPU, 64 GB RAM included) | $0.44 | /hr ($10.56/day) |
| Storage | not billed yet; planned $0.0001 | per GB-hour (1 GB = 10^9 bytes), no free allowance |
| Egress | "Egress and bandwidth: no fees on any plan" | – |
| Developer plan | $20/month, includes $20 credits each month | – |
| Team plan | $89/month + usage, 3 seats, $25 per extra seat | – |

**Quotes:**
- Serverless GPU page: "A serverless GPU is metered by the millisecond while its container runs, at the per-second rates below."
- Docs: Performance and Shared are billed per millisecond of active usage; "GPU-attached CPU and RAM use GPU rates."

**Notes**
- **CI runners:** sizes come from docs/v2/vm/github-runners. The docs say rates "come from the published Performance tier". Billing: "Beam bills Runner compute by the second while the VM is running." The VM is deleted when the job ends. Default limit: "100 concurrent Runners by default".
  - Comparison at 2 vCPU: Beam $0.003/min vs GitHub-hosted $0.006/min vs Blacksmith $0.004/min.
  - Speed claims: the docs say "2–3× faster than GitHub-hosted Runners". The marketing page says "Go 2x faster while saving 5x with Beam" and "Lower your GitHub Actions bill by 5x", and shows an example run of 1m 57s against "GitHub-hosted: 4m 10s".
  - **Conflict:** pricing.md lists a 4 vCPU / 8 GiB runner at $0.28/hr. The docs list 4 vCPU / 16 GiB at $0.006/min, which is $0.36/hr.
- **VMs, billing and disk:**
  - VMs are billed per second while running. "A stopped or paused VM releases its compute, so it stops accruing compute charges." Stop keeps the disk; pause keeps disk, RAM and processes.
  - Disk: "50 GiB of capacity over the base image" by default, up to 100 GiB with `--disk-size`. The planned storage charge would also apply while compute is stopped.
  - Idle sleep: `--ttl` sets it; `--ttl 0` disables it. No maximum runtime is stated.
  - Default VM is 4 CPU / 8 GiB.
- **VMs, GPU conflict:** the VM product page says VMs are CPU-only, but docs/vm/lifecycle and docs/sandbox/overview say "One GPU can be added with `--gpu RTX4090`".
- **Capacity tiers (docs):**
  - Performance: "No CPU sharing, not preemptible." New accounts default to it.
  - Shared: "Shared vCPUs, not preemptible", up to 8 vCPU / 16 GiB.
  - Spot: "may be interrupted with 30 seconds' notice". Spot functions and sandboxes fail if no capacity frees up within 20 minutes. A Spot VM gets a 30-second graceful shutdown and keeps its disk, but loses memory.
  - Tiered VMs and VM-backed sandboxes need at least 1 vCPU / 1 GiB.
  - A workload keeps its tier's prices from its first run.
- **Serverless billing:**
  - Billed while running, including `on_start` and keep-warm. Startup time and image pulls are not billed.
  - Default keep-warm: endpoints 180 s, task queues 10 s, pods 600 s. Endpoints are for tasks of "180 seconds or less".
  - Python sandbox defaults: 600-second lifetime, 1 CPU, 128 MiB.
  - Sandboxes "start in about half a second". Serverless containers "boot in seconds", with model loading extra.
  - No minimum charge is stated.
- **Credits and other costs:** unused monthly credits expire at renewal; purchased credits don't expire. Reserved machines bill hourly until released.
- **Regions:** not stated for VMs, sandboxes or runners. For clusters pricing.md says "Region: Flexible — best price, US, EU, APAC".
- **On-demand GPU conflict:** the serverless-GPU page FAQ says on-demand GPUs run "from $0.54/hr", while the rest of that page says $0.44/hr.

### 2. Modal
**Opened:** modal.com/pricing, modal.com/docs/guide/sandboxes

| item | rate as printed | unit |
|---|---|---|
| CPU (Functions) | $0.0000131 | /core/sec |
| Memory (Functions) | $0.00000222 | /GiB/sec |
| CPU (Sandbox, non-preemptible) | $0.00003942 | /core/sec |
| Memory (Sandbox, non-preemptible) | $0.00000667 | /GiB/sec |
| B300 | $0.001972 | /sec |
| B200 | $0.001736 | /sec |
| H200 SXM | $0.001261 | /sec |
| H100 SXM5 | $0.001097 | /sec |
| RTX PRO 6000 | $0.000842 | /sec |
| A100 80 GB | $0.000694 | /sec |
| A100 40 GB | $0.000583 | /sec |
| L40S | $0.000542 | /sec |
| A10 | $0.000306 | /sec |
| L4 | $0.000222 | /sec |
| T4 | $0.000164 | /sec |
| Volumes | $0.09 | /GiB/month, 1 TiB/month free |
| Egress | $0.04 | /GiB |

**Quotes:** "CPU $0.0000131 / core / sec", "Physical core (2 vCPU equivalent)", "Memory $0.00000222 / GiB / sec". Sandbox: "$0.00003942 / core / sec", "$0.00000667 / GiB / sec", "Sandboxes are billed at non-preemptible rates of 3x list price."

**Notes**
- A core is a physical core (2 vCPU). Minimum 0.125 cores and 128 MiB per container.
- Multipliers: region selection "1.15 - 1.75x base prices"; non-preemptible "3x base prices". Sandbox GPUs use the standard GPU rates.
- **Plans:**

| Plan | Fee | Monthly credits | Seats | Containers | GPU concurrency | Free egress/month |
|---|---|---|---|---|---|---|
| Starter | $0 + compute | $30 | up to 3 | 250 | 10 | 1 TiB |
| Team | $250 + compute | $100 | unlimited | 10,000 | 50 | 10 TiB |
| Enterprise | custom | custom | unlimited | custom | not specified | 100 TiB |

- Functions: containers stay alive 60 s after the last input, and that time is billed.
- Sandboxes are billed at `max(request, actual)`. Default lifetime is 5 minutes, maximum timeout 24 hours. `idle_timeout` exists, but the page gives no default for it.
- No RTX 4090 or 5090 is listed.

### 3. E2B
**Opened:** e2b.dev/pricing, docs.e2b.dev/faq/calculate-sandbox-price, docs.e2b.dev/sandbox/persistence

| item | rate as printed | unit |
|---|---|---|
| vCPU | $0.000014 | per vCPU-second |
| RAM | $0.0000045 | per GiB-second |
| Disk | Free (10 GiB Hobby / 20 GiB Pro) | – |
| Hobby | $0/month, one-time $100 usage credits | – |
| Pro | $150/month + usage | – |
| Enterprise | custom, $3,000 monthly minimum | – |

**Quote:** "| vCPU | $0.000014 per vCPU-second |", "| RAM | $0.0000045 per GiB-second |"

**Notes**
- Sessions: Hobby up to 1 hour, Pro up to 24 hours. Pausing and resuming resets the continuous-runtime limit.
- Concurrency: Hobby 10. Pro 100, raised to 600 by Pro+ ($650/month) or 1,100 by Pro++ ($1,150/month). SSO add-on $300/month.
- Sizes: 1–8 vCPU and 1–8 GiB, default 2 vCPU / 4 GiB per the pricing page. The docs FAQ says the default is 2 vCPU / 512 MiB, so the two pages conflict.
- Billing: "E2B bills per second, only while a sandbox is running." "Compute (vCPU and RAM) is not billed for paused or killed sandboxes."
- Paused sandboxes are kept indefinitely by default (retention can be set from 1 hour to 100 years). No storage charge for paused sandboxes is stated.
- Some accounts are asked for a one-time $5 card verification, which becomes credit.

### 4. Daytona
**Opened:** daytona.io/pricing, daytona.io/docs/billing/, /docs/limits/, /docs/sandbox-management/

| item | rate as printed | unit |
|---|---|---|
| vCPU | $0.0504 | /h |
| Memory | $0.0162 | /GiB/h |
| Storage | $0.000108 | /GiB/h ("Price per GiB after first 5 free") |
| Windows | $0.0858 | /vCPU/h |
| macOS | $0.0082 | /core/h |
| GPU, preemptible: B300 / B200 / MI355X / H200 / H100 / RTX PRO 6000 / L40S / RTX 5090 / RTX 4090 | $5.17 / $4.30 / $3.56 / $2.87 / $2.47 / $1.95 / $1.14 / $0.74 / $0.57 | /h |

**Quote:** "Compute, vCPU, $0.0504/h, Memory, GiB, $0.0162/h, Storage, GiB, $0.000108/h"

**Notes**
- Credits: "$200 in free compute included". Startups can get up to $50k. Free credits can't be used for GPU sandboxes.
- "All billing is calculated per second." No plan fee is shown.
- **Billing by state (docs/billing):**
  - Started: "Billed for all reserved resources."
  - Creating, starting, stopping, pausing: "Billed the same as started."
  - Stopped: "Billed for reserved disk only."
  - Paused (VM sandboxes only): disk only; "The preserved memory state is not billed."
  - Archived (container sandboxes only): "Not billed."
  - Deleted: snapshots made from it "remain billed for storage".
- **Sizes:** default "1 vCPU, 1GB RAM, and 3GiB disk". Organisation maximum per sandbox: "4 vCPUs, 8GB RAM, and 10GB disk".
- **Tiers** (vCPU / RAM / storage):

| Tier | Limits | Requirement |
|---|---|---|
| Tier 1 | 10 / 10 GiB (the Limits section says 20 GiB) / 30 GiB | email verified |
| Tier 2 | 100 / 200 GiB / 300 GiB | card linked + $25 top-up |
| Tier 3 | 250 / 500 GiB / 2000 GiB | $500 top-up |
| Tier 4 | 500 / 1000 GiB / 5000 GiB | $2000 top-up every 30 days |

- Egress is not stated.

### 5. Vercel Sandbox
**Opened:** vercel.com/docs/vercel-sandbox/pricing (page dated 2026-09-10). Rates are for the default region, iad1; other regions differ.

| item | Pro | Enterprise | Hobby included |
|---|---|---|---|
| Active CPU | $0.128/hour | $0.128/hour | 5 hours/month |
| Provisioned memory | $0.0212/GB-hour | same | 420 GB-hours/month |
| Creations | $0.60/1M | same | 5,000/month |
| Data transfer | "Included in Flat Rate CDN" | $0.15/GB | 20 GB/month |
| Snapshot storage | $0.08/GB-month | same | 15 GB lifetime |
| Drive storage | $0.05/GB-month | same | 15 GB lifetime |
| Drive reads / writes | $0.0015/GB / $0.004/GB | same | 30 GB/month each |

**Quote:** "| Sandbox Active CPU | 5 hours/month | $0.128/hour | $0.128/hour |", "| Sandbox Provisioned Memory | 420 GB-hours/month | $0.0212/GB-hour | $0.0212/GB-hour |"

**Notes**
- Active CPU counts only time the code uses the CPU: "Time spent waiting for I/O ... does not count", summed across vCPUs.
- Memory is billed on provisioned size for the whole runtime, idle included, in 1-minute minimum increments. "Each vCPU includes 2 GB of memory". vCPUs come as 1 or an even number from 2 to 32; default 2.
- Pro usage draws on the "$20/month credit" first.
- Hobby: after the quota, creation pauses and nothing is charged.
- Disk: 64 GB ephemeral NVMe on every plan.
- Limits by plan:

| Plan | Max vCPU / memory | Max session | Concurrent sandboxes |
|---|---|---|---|
| Hobby | 4 / 8 GB | 45 min | 10 |
| Pro | 8 / 16 GB | 24 h | 10,000 |
| Enterprise | 32 / 64 GB | 24 h | 10,000 |

- The session limit resets on stop and resume, so persistent sandboxes are "effectively unbounded". Default timeout is 5 minutes.
- Billable traffic: outbound internet data plus all traffic on exposed ports. Downloads are free.
- 19 regions. Snapshots expire 30 days after last use by default.

### 6. Cloudflare Containers / Sandbox SDK
**Opened:** developers.cloudflare.com/containers/pricing/, /sandbox/platform/pricing/, /containers/platform-details/limits/

| item | Workers Paid ($5/month) | unit |
|---|---|---|
| vCPU | 375 vCPU-minutes/month included, then $0.000020 | per vCPU-second |
| Memory | 25 GiB-hours/month included, then $0.0000025 | per GiB-second |
| Disk | 200 GB-hours/month included, then $0.00000007 | per GB-second |
| Egress, North America & Europe | $0.025 (1 TB included) | per GB |
| Egress, Oceania / Korea / Taiwan | $0.05 (500 GB included) | per GB |
| Egress, elsewhere | $0.04 (500 GB included) | per GB |

**Quotes:** "Containers are billed for every 10ms that they are actively running", "Memory and disk usage are based on the *provisioned resources* for the instance type you select, while CPU usage is based on *active usage* only." Rates: "375 vCPU-minutes/month + $0.000020 per additional vCPU-second", "25 GiB-hours/month included +$0.0000025 per additional GiB-second".

**Notes**
- **Instance types** (vCPU / memory / disk):

| Type | vCPU | Memory | Disk |
|---|---|---|---|
| lite | 1/16 | 256 MiB | 2 GB |
| basic | 1/4 | 1 GiB | 4 GB |
| standard-1 | 1/2 | 4 GiB | 8 GB |
| standard-2 | 1 | 6 GiB | 12 GB |
| standard-3 | 2 | 8 GiB | 16 GB |
| standard-4 | 4 | 12 GiB | 20 GB |

- Custom instance types are allowed from a minimum of 1/16 vCPU, 256 MiB and 2 GB, up to the per-instance limit of 4 vCPU / 12 GiB / 20 GB.
- Free plan: no Containers usage.
- Charges stop when the instance sleeps. Workers, Durable Objects (one per container) and Workers Logs are billed on top.
- Snapshots are free during the beta.
- Sandbox SDK: "pricing is determined by the underlying Containers platform".
- No maximum runtime is stated.

### 7. Blaxel
**Opened:** blaxel.ai/pricing, docs.blaxel.ai/Sandboxes/Overview

| item | rate as printed | unit |
|---|---|---|
| Sandbox active time | $0.0000115 | / GB RAM · second |
| Snapshot storage | $0.20 | / GB · month |
| Images | $0.045 | / GB · month |
| Volumes | $0.12 | / GB · month (provisioned size) |
| Batch jobs / MCP hosting | $0.000006 / $0.000007 | / GB RAM · second |
| Egress | "Included" | – |

**Quote:** "Time the sandbox spends actively running, billed by its allocated memory (CPU scales automatically)."

**Notes**
- No separate CPU charge. The docs give examples: "8 GB memory is allocated 4 CPU cores", and 16 GB gets 6 cores.
- Standby: "You stop paying for compute while a sandbox is suspended"; the snapshot storage rate still applies. Sandboxes scale to zero after a few seconds idle and resume in under 25 ms.
- Credits: "Up to $200 in free credits." Pay-as-you-go has no plan fee.
- Concurrency tiers: Tier 1 needs a $20/month top-up (50 sandboxes), Tier 2 $50/month (200).
- Support add-ons: $800 or $1,600/month plus a percentage of usage.
- No billing increment, minimum charge or fixed maximum runtime is stated. Starter quotas enforce time-to-live limits, but the values aren't listed.

### 8. Runloop
**Opened:** runloop.ai/pricing

| item | rate as printed | unit |
|---|---|---|
| Devbox CPU | $0.108 / $0.00003 | / CPU-hr / CPU-sec |
| Devbox memory | $0.0252 / $0.000007 | / GB-hr / GB-sec |
| Devbox storage | $0.00034236 | / GB-hr |
| Snapshot, blueprint and object storage | $0.000072 | / GB-hr |
| Blueprint build | $0.252 | / hour |
| Active Axon | $0.006 | / axon-hr |

**Quote:** "Devbox CPU: $0.108 / CPU-hr", "Devbox Memory: $0.0252 / GB-hr"

**Notes**
- The page doesn't say whether a "CPU" is a vCPU or a core.
- **Plans:**

| Plan | Fee | Free storage | Other |
|---|---|---|---|
| Basic | free + usage | 100 GB | – |
| Pro | $250/month + usage | 1 TB | Suspend and Resume is a Pro feature |
| Enterprise | custom | custom | – |

- New accounts get a $50 usage credit with a Pro trial.
- "Suspended devboxes do not accrue compute or memory charges"; storage continues.
- Not stated: egress, maximum runtime, billing increment.

### 9. CodeSandbox SDK / Together Code Sandbox
**Opened:** codesandbox.io/pricing and codesandbox.io/docs/* both returned HTTP 403, so nothing came from codesandbox.io. I used together.ai/pricing and docs.together.ai/docs/together-code-sandbox-legacy.md (the deprecated CodeSandbox SDK, which is self-serve).

| item | rate as printed | unit |
|---|---|---|
| Together Code Sandbox, per vCPU | $0.0446 | Price/Hour |
| Together Code Sandbox, per GiB RAM | $0.0149 | Price/Hour |
| Code Interpreter session (60 minutes) | $0.03 | per session |
| Shared filesystem | $0.16 | GiB/month |
| Legacy SDK credit | "$0.01486 per credit" | – |

Legacy SDK VM sizes:

| Size | Credits/hr | $/hr | CPU | RAM |
|---|---|---|---|---|
| Pico | 5 | $0.0743 | 2 cores | 1 GB |
| Nano | 10 | $0.1486 | 2 cores | 4 GB |
| Micro | 20 | $0.2972 | 4 cores | 8 GB |
| Small | 40 | $0.5944 | 8 cores | 16 GB |
| Medium | 80 | $1.1888 | 16 cores | 32 GB |
| Large | 160 | $2.3776 | 32 cores | 64 GB |
| XLarge | 320 | $4.7552 | 64 cores | 128 GB |

**Quote:** "Per vCPU | $0.0446", "Per GiB RAM | $0.0149"

**Notes**
- **Sizes closest to the requested shapes:**

| Requested shape | Closest legacy size |
|---|---|
| 1 vCPU / 1 GiB | Pico (2 cores / 1 GB), $0.0743/hr |
| 2 vCPU / 2 GiB | Pico or Nano |
| 2 vCPU / 4 GiB | Nano, $0.1486/hr |
| 2 vCPU / 8 GiB | Micro (4 cores / 8 GB), $0.2972/hr |
| 4 vCPU / 8 GiB | Micro (4 cores / 8 GB), $0.2972/hr |

- "Cores" isn't defined as vCPU or physical.
- Legacy billing is by the minute: 3 min 25 s is billed as 4 min.
- Legacy plans: Build is free (10 concurrent VMs). Scale is $170/month with 1,100 credits and 250 concurrent VMs.
- Together's new sandbox: default 1 vCPU / 2 GiB, CPU 0.1–16, memory 1–8 GB per CPU. No billing increment is stated.
- Hibernation billing is not stated.

### 10. Optional providers

**Morph Cloud** (opened cloud.morph.so/web/subscribe; www.cloud.morph.so did not resolve)
- MCU = 1 vCPU-hour + 4 GB RAM-hours + 16 GB disk-hours, or 5 TB snapshot-hours. "Based on standard MCU rate of $0.05". Devbox usage: "MCUs = max(vCPUs, ceil(RAM/4GiB), ceil(disk/16GiB))".
- Plans:

| Plan | Fee | Included MCUs |
|---|---|---|
| Developer | $0/month | 0 |
| Team | $40/month | 1000 |
| Scale | $250/month | 7500 |

- GitHub Actions runners:

| Runner | Rate | Size |
|---|---|---|
| Small | 3 MCU/hr | 2 vCPU / 4 GB / 40 GB |
| Medium | 5 MCU/hr | 4 vCPU / 8 GB / 80 GB |
| Large | 10 MCU/hr | 8 vCPU / 16 GB / 160 GB |

**Freestyle** (opened freestyle.sh/pricing)

| Item | Rate | Free allowance (Free plan) |
|---|---|---|
| vCPU | "Hour of vCPU \| $0.04032" | 200 per month |
| Memory | "Hour of GiB Memory \| $0.0129" | 400 per month |
| Storage | $0.000086 per GiB-hour | 60,000 per month |
| Egress | $0.02/GB | 50 free; 500 on paid plans |

- Plans: Free $0 (allowances are hard stops); Hobby $50/month; Pro $500/month; Enterprise custom.
- Not stated: paused billing, billing increment, maximum runtime.

**Novita Agent Sandbox** (opened novita.ai/sandbox, docs.novita.ai/guides/sandbox-pricing.md)
- Rates: "$0.0000098 / vCPU-second" ($0.03528/vCPU/hour) and "$0.0000032 / GiB-second" ($0.01152/GiB/hour). Sizes 1–8 vCPU and 1–16 GiB.
- Billed per second. "CPU and memory billing stops" while paused; saved state still pays storage.
- Storage: disk "Currently free". Templates and snapshots cost $0.00009/GiB/hour above a shared 60 GiB allowance.
- Limits: free tier 5 concurrent sandboxes and 1-hour sessions; paid tier (any balance above $0) 100 concurrent and 24 hours. No plan fees.
- A Novita blog gives a different memory rate ($0.0000016); I did not open it.

**DigitalOcean Harness Runtime** (opened docs.digitalocean.com/.../agent-harness-runtime/details/pricing/)
- Rates: $0.044 per vCPU-hour on CPU actually consumed; $0.0095 per GB-hour on allocated memory; volumes, snapshots and templates $0.05 per GiB-month; egress $0.01/GiB. Billed "per second of active compute".
- Pausing stops compute charges.
- Shape prices at full CPU:

| Shape | Price/hr |
|---|---|
| 1 vCPU / 1 GB | $0.0535 |
| 2 vCPU / 2 GB | $0.107 |
| 2 vCPU / 4 GB | $0.126 |
| 4 vCPU / 8 GB | $0.252 |
| 16 vCPU / 32 GB | $1.008 |

- Plans: Pro $50/month (15% off) and Team $200/month (20% off).

**Fly.io Sprites** (opened fly.io/sprites)
- Rates: CPU $0.0385/CPU-hour (cumulative CPU used); memory $0.021875/GB-hour (actual memory used); hot storage $0.000683/GB-hour; cold storage $0.000027/GB-hour.
- Warm and cold Sprites pay no compute, only storage. Billed hourly.
- Credits: $1 free trial; the Free plan includes $5 of usage per month.
- Plans: Hero $100/month; Mythic $2,000/month.

**Northflank** (opened northflank.com/pricing)
- Rates: CPU "$0.01667/ vCPU / hour"; memory "$0.00833/ GB / hour"; persistent disk $0.11657/GiB/month; egress $0.06/GB. "Billed to the second".
- Free Sandbox tier: up to $20/month of resources.
- The page doesn't say whether vCPUs are shared or dedicated.

---

### Not verified
- **codesandbox.io:** /pricing and docs returned 403. CodeSandbox figures above come from Together's legacy docs only.
- **Beam:**
  - CPU-tier rates for VMs and sandboxes: VM page fields read "See pricing", and I did not re-read the main price page you already have.
  - Billing of paused or stopped compute beyond "stops accruing compute charges".
  - Regions for VMs, sandboxes and runners.
  - Bring-your-own-cloud management fee: $0.019/hr per vCPU and $0.009/hr per GB appeared only in a search snippet. The docs page I opened gives no amount.
  - Maximum VM size and runtime.
- **Modal:** default `idle_timeout`, and whether idle sandbox time is billed.
- **E2B:** storage charges for paused sandboxes, and the Enterprise session length.
- **Daytona:**
  - Default auto-stop, auto-archive and auto-delete intervals and maximum runtime; the sections were truncated in the fetch.
  - Egress.
  - Snapshot storage rate.
  - Which line the "first 5 free" footnote covers.
- **Vercel:** non-iad1 regional rates, and the Pro plan's own fee (not on the sandbox page).
- **Cloudflare:** maximum runtime, and Durable Objects / Workers rates (not on the pages opened).
- **Blaxel:** billing increment, minimum charge, list of sizes, TTL values.
- **Runloop:** whether a "CPU" is a vCPU or a core; egress; maximum runtime; billing increment.
- **Together Code Sandbox:** billing increment and hibernation billing.
- **Morph:** idle and paused billing; the main pricing page did not resolve.
- **Freestyle:** paused billing and maximum runtime.
- **Novita:** egress and free credits.
- **Fly Sprites:** fees for tiers other than Hero and Mythic.

## N4. CI runners

*Prices of hosted CI runners. Returned 1 December 2026.*

Prices are USD unless marked. The $/hr column is the 4 vCPU per-minute rate × 60. "NV" means not verified.

| Provider | 2 vCPU (RAM / disk) $/min | 4 vCPU (RAM / disk) $/min | 4 vCPU $/hr | Arm 4 vCPU $/min | Rounding | Free minutes | Plan fee needed for the rate | URL opened |
|---|---|---|---|---|---|---|---|---|
| GitHub Actions | 0.006 (standard 2-core: 8 GB, 14 GB SSD) | 0.012 (larger 4-core: 16 GB, 150 GB SSD) | 0.012×60 = 0.72 | 0.008 | Each job rounded up to the whole minute | Public repos: free, unlimited (standard runners). Included compute per month: Free $12, Pro/Team $18, Enterprise Cloud $300 | None for pay-as-you-go. Seat prices NV | docs.github.com/en/billing/reference/actions-runner-pricing; …/runners/github-hosted-runners; …/runners/larger-runners; …/product-billing/github-actions |
| AWS CodeBuild (us-east-1, on-demand EC2) | general1.small 0.005 (2 vCPU; price list says 3 GB, docs say 4 GiB; 64 GB) | general1.medium 0.010 (4 vCPU; price list says 7 GB, docs say 8 GiB; 128 GB) | 0.010×60 = 0.60 | arm1.medium 0.007 (8 GiB) | EC2: rounded up to the minute. Lambda: rounded up to the second | 100 build-min/month on general1.small or arm1.small; 6,000 build-sec on lambda 1GB types | None | aws.amazon.com/codebuild/pricing/ (no per-type prices rendered); AWS Price List file pricing.us-east-1.amazonaws.com/offers/v1.0/aws/CodeBuild/current/us-east-1/index.json; CodeBuild compute-types docs |
| GitLab.com | small: factor 1 → $0.010 at add-on price (8 GB, 30 GB) | medium: factor 2 → $0.020 (16 GB, 50 GB) | 0.020×60 = 1.20 | medium arm64: factor 2 → 0.020 (Premium/Ultimate only) | Job seconds ÷ 60 × factor; no rounding stated | Free 400, Premium 10,000, Ultimate 50,000 compute-min per top-level group per month | Add-on available on all plans. Premium $29/user/mo (billed annually) | about.gitlab.com/pricing/; docs.gitlab.com/ci/pipelines/compute_minutes/; docs.gitlab.com/ci/runners/hosted_runners/linux/ |
| CircleCI ($15 per 25,000 credits = $0.0006/credit) | Medium, 10 cr/min = 0.006 (Docker 4 GB; Linux VM 7.5 GB) | Large, 20 cr/min = 0.012 (Docker 8 GB; VM 15 GB) | 0.012×60 = 0.72 | Docker 26 cr = 0.0156; VM 20 cr = 0.012 | Per second, rounded up to the second and then to the next credit | 30,000 credits/month (Free and Performance) | Performance "starting at" $15/mo, 5 users included, then $15/user/mo | circleci.com/pricing/; circleci.com/product/features/resource-classes/; circleci.com/docs/guides/plans-pricing/plan-overview/ |
| Blacksmith | 0.004 (8 GB, 80 GB) | NV (16 GB, 80 GB) | NV | NV (2 vCPU Arm: 0.0025) | NV | 3,000 x64 2 vCPU min per month per org | None listed | blacksmith.sh/pricing; docs.blacksmith.sh/blacksmith-runners/overview(.md) |
| Depot | 0.006 (8 GB, 100 GB) | 0.012 (16 GB, 130 GB) | 0.012×60 = 0.72 | 0.012 (16 GB, 130 GB) | NV for runners (the pricing intro says "pay per second") | Plan-included only | Developer $20/mo (2,000 GHA min); Startup $200/mo (20,000 min) | depot.dev/pricing; depot.dev/docs/github-actions/runner-types |
| Namespace | 2 vCPU / 4 GB: 0.002 prepaid, 0.003 overage | 4 vCPU / 8 GB: 0.004 prepaid, 0.006 overage | 0.004×60 = 0.24 prepaid (0.36 overage) | NV | Per minute, 1-minute minimum, "round the next 15 seconds down" | 30-day trial (no minute amount) | Team $100/mo (100,000 unit-min); Business $250/mo (250,000). Developer $0 "pay per use" (rate not stated) | namespace.so/pricing |
| Ubicloud | Standard 0.00125 (8 GB, 75 GB); Premium 0.002 | Standard 0.00250 (16 GB, 150 GB); Premium 0.004 | Standard 0.0025×60 = 0.15; Premium 0.004×60 = 0.24 | 0.00250 (12 GB, 150 GB) | Per-minute granularity | $2.5/month credit (= 1,250 min) | None listed | ubicloud.com/docs/about/pricing; …/github-actions-integration/runner-types |
| WarpBuild | 0.004 (8 GB) | 0.008 (16 GB) | 0.008×60 = 0.48 | 0.006 (16 GB) | Per minute | Amount not stated | None listed for CI runners | warpbuild.com/pricing |
| BuildJet (page says shut down) | AMD64 0.004 (8 GB) | AMD64 0.008 (16 GB) | 0.008×60 = 0.48 | NV | NV | NV | None listed | buildjet.com/for-github-actions |
| RunsOn (your AWS account) | AWS spot x64: 0.0007 (m8a/c6i/c7i.large) | AWS spot x64: 0.0013 (m8a/c6i/c7i.xlarge) | 0.0013×60 = 0.078 (spot) | Spot: t4g.xlarge 0.0010, m8g.xlarge 0.0016, c8g.xlarge 0.0017 | AWS bills to the second | Free licence for OSS/non-profits | Licence €300–€3,600/yr. No per-minute fee | runs-on.com/pricing/ |
| Buildkite hosted agents ($0.004 per vCPU-min) | Small 0.008 (4 GB) | Medium 0.016 (16 GB) | 0.016×60 = 0.96 | Same as AMD64 (paraphrased by the fetch, not verbatim) | Metered to the second, no minimums, no rounding | Free: 2,000 Linux vCPU-min/mo. Pro: 4,000 AMD64 vCPU-min/mo | Pro $30 per active user/mo | buildkite.com/pricing |
| Bitbucket Pipelines | 1x (2 CPU, 4 GB, 64 GB) = $10/1,000 min = 0.010 | 2x (4 CPU, 8 GB, 64 GB) = 2 build-min/min = 0.020 | 0.020×60 = 1.20 | Not listed | NV | Free 50, Standard 2,500, Premium 3,500 min/month | Standard $3.65/user/mo; Premium $8/user/mo | atlassian.com/software/bitbucket/pricing; support.atlassian.com …/global-options/, …/limitations-of-bitbucket-pipelines/, …/kb/how-build-minutes-seconds-are-calculated… |
| Cirrus Runners (optional) | n/a: flat $150/month per runner, unlimited minutes (Linux x86 16 vCPU / 48 GB; arm64 8 vCPU / 24 GB) | | | | | | | cirrus-runners.app/pricing/ |
| Actuated (optional, your own servers) | n/a: flat $150/mo for the first server, $125 for each additional; unlimited minutes | | | | | | | actuated.com/pricing |

### Self-hosted runner and platform fees

| Provider | Fee for self-hosted / BYOC runners |
|---|---|
| GitHub | A $0.002/min fee was announced for 2026-03-01 and then postponed with no new date. Current docs list self-hosted runners as free (they do not reduce included compute). |
| GitLab | "Execution on your own runners will not use your compute minutes and is unlimited." |
| CircleCI | "CircleCI doesn't charge per build minute on self-hosted runners." The organisation needs at least one credit. |
| Buildkite | Self-hosted agents on Pro: "10 included, then $3.50 agent/month" (a monthly per-agent fee, not per minute). |
| WarpBuild | BYOC: $0.002/min for Linux runners. |
| RunsOn | Licence only, no per-minute fee. |

### Verbatim quotes and notes

- **GitHub**
  - Pricing rows: "| Linux 2-core (x64) | `actions_linux` | $0.006 |"; "| Linux 2-core (arm64) | `actions_linux_arm` | $0.005 |"; "| Linux 4-core | `linux_4_core` | $0.012 |"; "| Linux 4-core | `linux_4_core_arm` | $0.008 |".
  - Rounding: "GitHub rounds the minutes and partial minutes each job uses up to the nearest whole minute."
  - Specs: private-repo standard runner "Linux | 2 | 8 GB | 14 GB | x64"; larger runner "| 4 | 16 GB | 150 GB | x64, arm64 |".
  - Included compute: "As a guide, $300 USD covers 50,000 minutes on a standard Linux runner at $0.006 USD per minute."
  - 2026 change (changelog and github.com/resources/insights/2026-pricing-changes-for-github-actions): "We are continuing to reduce hosted-runners prices by up to 39% on January 1, 2026." and "We're postponing the announced billing change for self-hosted GitHub Actions to take time to re-evaluate our approach." No new date is given.
  - The same page says: "the new Actions cloud platform charge is already included into the reduced meter price" (for hosted runners).
  - Secondary source (runs-on.com/blog/github-self-hosted-runner-fee-2026/, November 2026 update): "the fee is still suspended."
- **AWS CodeBuild**
  - The pricing page shows rates only in its worked examples ("$0.005 per build minute for build.general1.small"). Free tier: "100 total build minutes per month with the general1.small or arm1.small instance types". Rounding: "rounded up to the nearest minute."
  - Figures come from AWS's official Price List file, publicationDate "2026-09-11T12:46:25Z". Raw entries: "AWS CodeBuild - Build minutes on build.general1.medium - US East (Northern Virginia)" … "USD" : "0.0100000000"; general1.small "0.0050000000"; general1.large (8 vCPU, 15 GB) "0.0200000000"; "Build-Min:ARM:g1.small" "0.0034000000" (2 vCPU); "arm1.medium" "0.0070000000"; "build.arm1.large" "0.0150000000" (8 vCPU, 16 GiB).
  - Lambda, per second (vCPU/memory from the price list):

    | Size | x86-64 $/sec | Arm $/sec |
    |---|---|---|
    | 1GB (1 vCPU) | 0.00002 | 0.00001 |
    | 2GB (2 vCPU) | 0.00004 | 0.00002 |
    | 4GB (2 vCPU) | 0.00008 | 0.00004 |
    | 8GB (4 vCPU) | 0.00016 | 0.00008 |
    | 10GB (6 vCPU) | 0.00020 | 0.00010 |

    Lambda disk is 10 GB.
- **GitLab**
  - "$10per 1,000 minutes, one time payment" (as printed on the page).
  - Cost factors: Linux x86-64 small 1, medium 2, large 3, xlarge 6, 2xlarge 12; Arm64 small 1, medium 2, large 3.
  - Formula: "Job duration / 60 * Cost factor".
- **CircleCI**
  - "$15 for every additional 25,000 credits"; "Medium | 2 CPU | 4 GB RAM | 10 credits/min"; "Large | 4 CPU | 8 GB RAM | 20 credits/min".
  - "CircleCI rounds usage up to the nearest second, and then up to the nearest credit."
- **Blacksmith**
  - Pricing page: "$0.004" "/min" (Ubuntu x64) and "$0.0025" "/min" (Ubuntu ARM), shown beside a vCPU selector. The page text does not tie either price to a size.
  - Docs: "For billing purposes, `1 ARM 2vCPU minute = 0.625 x64 2vCPU minutes`." This ratio matches $0.0025 / $0.004.
  - Docs: "Our runners are exactly half the cost of GitHub's per minute."
- **Depot**
  - Docs rows: `depot-ubuntu-24.04` 2 CPU, 8 GB, 100 GB, $0.006; `depot-ubuntu-24.04-4` 4 CPU, 16 GB, 130 GB, $0.012. The Arm labels are priced the same.
  - Pricing page: "$0.006 per minute" for the "Base 2-vCPU Linux runner".
- **Namespace**
  - "| 2 vCPU | 4 GB | … | 2 | $0.002 / min | $0.003 / min |"
  - "While we account for a minimum of 1 minute, we always round the next 15 seconds down."
  - Linux arm64 runs on "AmpereOne or on Apple Silicon". No AmpereOne price is listed.
- **Ubicloud**
  - Rows: "| 2 | 8GB | $0.00125/min | $0.00600/min |"; "| 4 | 16GB | $0.00250/min | $0.01200/min |"; Premium "| 4 | 16GB | $0.004/min | $0.012/min |"; arm64 "| 4 | 12GB | $0.00250/min | $0.00800/min |".
  - "We calculate resource consumption at per minute granularity and bill monthly."
  - The runner-types doc says "Premium runners are enabled by default."
- **WarpBuild**
  - "| 2vCPU, 8GB RAM | $0.004 |", "| 4vCPU, 16GB RAM | $0.008 |"; arm64 "| 4vCPU, 16GB RAM | $0.006 |".
  - "CI runners are billed on a per-minute basis"; BYOC "| Linux Runners | $0.002/min |".
- **BuildJet**
  - "BuildJet for GitHub Actions has been shut down."
  - Raw page order: "AMD64 / ARM … 2 vCPU 8 GB RAM $0.004 / min $0.008 / min; 4 vCPU 16 GB RAM $0.008 / min $0.016 / min".
  - The second price in each row equals GitHub's pre-2026 rate. It looks like a comparison column, not an ARM price, so the ARM price is NV.
- **RunsOn**
  - Basis of the spot figures: "spot prices (7-day average, cheapest zone) · us-east-1 · incl. 30GB gp3 @ 400 MB/s billed by AWS, to the second".
  - Licence row: "Starter < 50k jobs/mo €300 / yr"; Sponsorship tier €3,600/yr.
  - The page says "AWS bills you for the instances at spot prices, with no markup".
- **Buildkite**
  - "$0.004 USD per vCPU minute"; "4 vCPU, 16GB RAM" "$0.016" "per minute".
  - "metered to the second, with no minimums and no rounding."
- **Bitbucket**
  - Pricing page: "Get 1,000 more minutes or 100 GB for $10 a month." and "a 5-minute step on a 2× runner would count as 10 build minutes."
  - Size table: "| 1x | 2 | 4 | 64GB |", "| 2x | 4 | 8 | 64GB |".
  - Included minutes: "Build minutes: 2,500 min/month" (Standard).
  - The same docs page elsewhere says the default step has "4GB of memory, 4 CPUs", which conflicts with the table.

### Not verified
- **GitHub:** Team and Enterprise seat prices; whether larger runners can draw on included compute; any self-hosted fee date after the postponement.
- **AWS CodeBuild:** the pricing page does not render per-type prices, so all rates come from the AWS Price List file. The price list and the docs disagree on memory (3 vs 4 GiB, 7 vs 8 GiB).
- **GitLab:** how usage is rounded.
- **CircleCI:** disk sizes.
- **Blacksmith:** 4 vCPU x64 price, 4 vCPU Arm price, and rounding. The docs pricing pages I tried returned 404.
- **Depot:** runner billing granularity; whether the included minutes are counted at 2 vCPU.
- **Namespace:** Arm (AmpereOne) price; the Developer plan's pay-per-use rate.
- **Ubicloud:** a 2026-04-27 Ubicloud price-adjustment post appeared in search results quoting $0.0010/min for standard runners. I did not open it. The docs page I opened shows $0.00125.
- **WarpBuild:** disk size; free credit amount.
- **BuildJet:** ARM price, rounding, free minutes, and the shutdown date.
- **RunsOn:** on-demand per-minute prices (shown only behind a toggle); RAM per instance.
- **Buildkite:** disk sizes; the Arm rate is a paraphrase from the fetch tool, not verbatim.
- **Bitbucket:** rounding; Arm runners; whether self-hosted runners use build minutes.
- **Not checked:** Tenki (tenki.cloud/pricing redirects to luxor.ai/pricing, which I did not open), Latitude, and Hetzner-based runner services.

## N5. App platforms

*Prices of container and app platforms. Returned 1 December 2026.*

Every figure below comes from a page opened today. In three places I could not use WebFetch on the rendered pricing page and read another official source, labelled in each section:
- **Fly.io:** the per-second preset table comes from the source of Fly's own docs on GitHub.
- **Cloud Run:** WebFetch could not read the 3 MB page, so I read the same page with curl.
- **Azure:** the page shows "$-" placeholders, so the rates come from Microsoft's Retail Prices API.

---

### 1. Fly.io Machines
**URLs:**
- https://docs.fly.io/about/pricing (fly.io/docs/about/pricing redirects here)
- https://docs.fly.io/about/billing
- Official docs source, because the rendered table is empty: https://raw.githubusercontent.com/superfly/docs/main/snippets/RegionPricingSelector.jsx

**Unit rates** (iad, multiplier 1; ams is ×1.0385; month = 30 days):

| item | rate | unit |
|---|---|---|
| Shared vCPU (includes 0.25 GB RAM per vCPU) | $0.0000008465 | per vCPU-second |
| Performance (dedicated) vCPU (includes 2 GB RAM per vCPU) | $0.000012732 | per vCPU-second |
| Additional RAM | $0.000002316 per GB-second / $6.00 | per GB/month |
| Stopped or suspended Machine (rootfs) | $0.15 | per GB/month |
| Volume (provisioned capacity) | $0.15 | per GB/month |
| Snapshots | $0.08, first 10 GB free | per GB/month |
| Egress to internet / cross-region private: N. America, Europe | $0.02 / $0.006 | per GB |
| Egress: APAC, Oceania, S. America | $0.04 / $0.015 | per GB |
| Egress: Africa, India | $0.12 / $0.050 | per GB |
| Dedicated IPv4 | $2 | per month |

**Presets nearest the shapes** (iad, per second / per month):

| Preset | RAM | per second | per month |
|---|---|---|---|
| shared-cpu-1x | 1GB | $0.00000258 | $6.70 |
| shared-cpu-2x | 2GB | $0.00000517 | $13.39 |
| shared-cpu-2x | 4GB | $0.00000980 | $25.40 |
| shared-cpu-4x | 8GB | $0.00001960 | $50.80 |
| performance-1x | 2GB | $0.00001273 | $33.00 |
| performance-1x | 8GB | $0.00002663 | $69.02 |
| performance-2x | 4GB | $0.00002546 | $66.00 |
| performance-2x | 8GB | $0.00003473 | $90.01 |
| performance-4x | 8GB | $0.00005093 | $132.01 |
| performance-4x | 16GB | $0.00006946 | $180.03 |

- **Other rows:** shared-cpu-1x 256MB $2.19 / 512MB $3.69 / 2GB $12.70; shared-cpu-2x 512MB $4.39 / 1GB $7.39; shared-cpu-4x 1GB $8.78 / 2GB $14.78 / 4GB $26.79; shared-cpu-8x 2GB $17.55 / 4GB $29.56 / 8GB $53.57 / 16GB $101.58; performance-8x 16GB $264.01 / 32GB $360.06 / 64GB $552.16.
- **Largest listed RAM:** the shared-cpu-2x list stops at 4GB.

**Verbatim:** "Machines are billed by the second while they're running, so an always-on Machine costs slightly more in a 31-day month."

**Notes:**
- No plan fee. The rendered page shows only six preset rows and names iad and ewr as the lowest-priced regions.
- **Free plan:** $5 of usage each month once a card is added, plus a $1 credit without a card; up to 3 Machines.
- **Reservations:** regional 30% off ($5–$2,000/month, 12 months prepaid); global 20% prepaid or 10% monthly ($100–$50,000/month).
- **Stopped volumes:** volumes attached to stopped Machines are billed.
- "Some older organizations pay different rates" for egress.
- **GPUs:** the pricing page never mentions them, and the GPU docs page now redirects to the blog post "wrong-about-gpu", which shows no prices. See Not verified.

### 2. Fly Sprites
**URL:** https://fly.io/sprites (sprites.dev redirects here)

| item | rate as printed | unit |
|---|---|---|
| CPU | $0.0385 | per CPU-hour (cumulative usage from cpu.stat) |
| Memory | $0.021875 | per GB-hour (actual usage) |
| Hot storage | $0.000683 (≈ $0.50/GB-month) | per GB-hour, while awake |
| Cold storage | $0.000027 (≈ $0.02/GB-month) | per GB-hour, for as long as kept |
| Bandwidth | "isn't metered today" | |

**Verbatim:** "CPU at $0.0385/CPU-hour, RAM at $0.021875/GB-hour, and hot storage at $0.000683/GB-hour (≈ $0.50/GB-month)."

**Notes:**
- "All resources are billed hourly, based on actual usage."
- **Idle:** "A Sprite is billable only while it's running; warm and cold Sprites are not billed for compute." Only storage bills while it exists.
- **Plans:** $1 trial credit with no card; Free plan gives "$5 of usage every month".
- **Plan tiers named:** Adventurer, Veteran, Hero ($100/mo, includes 1,200 CPU-hours, 4,800 RAM GB-hours, 150 GB storage), Champion, Legend, Epic, Mythic ($2,000/mo).
- Each Sprite has a 100 GB volume, billed on the storage actually used.

### 3. Northflank
**URLs:**
- https://northflank.com/pricing
- https://northflank.com/docs/v1/application/billing/pricing-on-northflank
- https://northflank.com/docs/v1/application/billing/resource-plans-and-quotas

| item | rate as printed | unit |
|---|---|---|
| CPU (Northflank Cloud) | $0.01667 | / vCPU / hour |
| Memory | $0.00833 | / GB / hour |
| BYOC | $0.02083 per node vCPU per hour; memory not billed | |
| Persistent disk | $0.11657 | / GiB / month (first 3,000 IOPS and 140 MiB/s per disk included) |
| Extra IOPS / throughput | $7.37 per 1,000 IOPS; $5.85 per 100 MiB/s | / month |
| Egress (ingress free) | $0.06 | / GB |
| Egress gateway | $15.00 | / gateway / month |
| nf-compute-50 (0.5 vCPU / 1 GB) | $0.01667/hr | $12.00/mo |
| nf-compute-100-2 (1 / 2 GB) | $0.03333/hr | $24.00/mo |
| nf-compute-200 (2 / 4 GB) | $0.06667/hr | $48.00/mo |
| nf-compute-400 (4 / 8 GB) | $0.13/hr | $96.00/mo |
| nf-compute-800-1 (8 / 16 GB) | $0.27/hr | $192.00/mo |
| GPU: L4 24 GB (1×/2×/4×/8×) | $0.80 | / hour |
| GPU: A100 40 GB | $1.42 | / hour |
| GPU: A100 80 GB | $1.76 | / hour |
| GPU: H100 80 GB (8× only) | $2.74 | / hour |
| GPU: RTX PRO 6000 96 GB | $3.00 | / hour |
| GPU: H200 141 GB (8× only) | $3.14 | / hour |
| GPU: B200 180 GB (8× only) | $5.87 | / hour |
| BYOC GPU | $1.00 | / GB VRAM / month |

**Verbatim:** "$0.01667/ vCPU / hour"; "Billed to the second, with no seat fees."

**Notes:**
- **Plans:** Sandbox is free: "Up to $20/mo of resources on Northflank Cloud", 2 services, 2 jobs, 1 database, "Always on, no sleeping", card required. Pay as you go is usage-based. Enterprise is custom.
- **Plans matching the shapes** (docs list): nf-compute-100-1 (1/1 GiB), nf-compute-200-4 (2/4), nf-compute-200-8 (2/8), nf-compute-400 (4/8). No 2 vCPU / 2 GiB plan is listed.
- **Missing prices:** only 5 of the 21 plan prices are printed. The other rows are hidden behind "Show all 21 plans".
- The only GPU card with 24 GB is the L4. There is no L40S, A10 or T4.

### 4. Railway
**URL:** https://railway.com/pricing

| item | rate as printed | unit |
|---|---|---|
| CPU | $0.00000772 per vCPU/s | $20 per vCPU (month) |
| Memory | $0.00000386 per GB/s | $10 per GB (month) |
| Volumes | $0.00000006 per GB/s | $0.15 per GB (month) |
| Egress | $0.05 per GB (services) | |
| Object storage | $0.015 per GB-month, free egress | |
| Free | $0/month with $1 of monthly usage credits | max 1 vCPU / 0.5 GB per service |
| Free Trial | $5 one-time credit (30 days) | 2 vCPU / 1 GB |
| Hobby | $5/month, including $5 of monthly usage credits | 48 vCPU / 48 GB, 6 replicas |
| Pro | $20/month per workspace, including $20 of monthly usage credits | 1,000 vCPU / 1 TB |
| Enterprise | Custom | |

**Verbatim:** "| CPU | $0.00000772 per vCPU/s | $20 per vCPU |"

**Notes:**
- Railway charges per second "for the CPU, memory, and disk your services actually use".
- "Services are serverless: they sleep after 5 to 10 minutes without outbound traffic" applies to the Free plan. "Hobby and above run always-on." "stopped services cost nothing."
- Shared vs dedicated CPU is not stated.

### 5. Koyeb
**URLs:**
- https://www.koyeb.com/pricing
- https://www.koyeb.com/docs/reference/instances
- https://www.koyeb.com/docs/run-and-scale/scale-to-zero
- https://www.koyeb.com/docs/reference/volumes

**Standard CPU instances** (docs; per second / per hour / per month):

| Type | vCPU / RAM / disk | $/sec | $/hr | $/mo |
|---|---|---|---|---|
| small | 1 / 1GB / 10GB SSD | 0.000004 | 0.0144 | 10.71 |
| medium | 2 / 2GB / 20GB | 0.000008 | 0.0288 | 21.43 |
| large | 4 / 4GB / 40GB | 0.000016 | 0.0576 | 42.85 |
| xlarge | 8 / 8GB / 80GB | 0.000032 | 0.1152 | 85.71 |
| eco-large | 2 / 4GB / 20GB | 0.000008 | 0.0288 | 21.43 |
| eco-xlarge | 4 / 8GB / 20GB | 0.000016 | 0.0576 | 42.85 |

- Eco instances are offered only in Washington D.C., Frankfurt and Singapore.
- **Other sizes:** nano 0.25/256MB $2.68; micro 0.5/512MB $5.36; 2xlarge 16/16GB $172; 3xlarge 24/32GB $343; 4xlarge 32/64GB $686; 5xlarge 40/128GB $1371.
- **Free Instance:** 0.1 vCPU / 512MB, one per organization.

**GPU instances** ($/hr; docs also print $/sec and $/mo):
- RTX-4000-SFF-ADA 20GB: 0.50
- L4 24GB: 0.70
- RTX-A6000 48GB: 0.75
- L40S 48GB: 1.20
- A100 80GB: 1.60
- A100 SXM: 2.15 (pricing page only)
- RTX-PRO-6000 96GB: 2.20
- H100 80GB: 2.50
- H200 141GB: 3.00
- B200 180GB: 5.50
- Multi-GPU: 2x A100 3.20, 4x 6.40, 8x 12.80; 2x/4x/8x A100 SXM 4.30 / 8.60 / 17.20; 2x/4x/8x H100 5.00 / 10.00 / 20.00; 2x/4x/8x H200 6.00 / 12.00 / 24.00
- N300s: request access
- The L4 and L40S vCPU and RAM differ between the two pages. Pricing page: L4 6 vCPU / 32 GB, L40S 15 vCPU / 64 GB. Docs: L4 15 vCPU / 44 GB, L40S 30 vCPU / 92 GB.

**Plans and other rates:**

| item | rate as printed |
|---|---|
| Pro | "$29/mo" + compute; includes $10 compute |
| Scale | "$299/mo" + compute; includes $100 compute |
| Enterprise | custom (from $1,000/mo + compute) |
| Included bandwidth | 1 TB/mo |
| Additional bandwidth | $0.02/GB (EU/US), $0.04/GB (Asia); the FAQ says $0.04/GB |
| Custom domains | 10 free, then $0.20/mo |
| Postgres storage | $0.50/mo per GB |

**Verbatim:** "Services are charged depending on the effective usage, starting at $0.000006/second."

**Notes:**
- "Processing is accounted per second and billing is rounded up to the nearest unit."
- **Scale to zero:** needs a Standard CPU or GPU instance with min = 0. Default idle period is 5 min (up to 6 h on Pro, 12 h on Scale/Enterprise). The page says it means "only paying for real compute usage". Light Sleep is "available at no cost" during preview.
- **Volumes:** "volumes must be between 1 and 10 Gigabytes in size". No volume price is printed; the pricing page says volumes and snapshots are included in plans.
- Shared vs dedicated CPU is not stated.

### 6. Render
**URLs:**
- https://render.com/pricing
- https://render.com/docs/free

**Instance types nearest the shapes:**

| shape | instance | price |
|---|---|---|
| A | 1 CPU / 2 GB | $25/month |
| B, C | 2 CPU / 4 GB | $85/month |
| D | 2 CPU / 8 GB | $135/month |
| E | 4 CPU / 8 GB | $175/month |

- **Other sizes:** Free 512 MB $0; 0.5 CPU / 512 MB $7; 2c-16g $200; 4c-16g $225; 4c-32g $350; 8c-16g $300; 8c-32g $450; 8c-64g $1,000; 12c-24g $450; 12c-48g $800; 12c-96g $1,500.

**Other rates:**

| item | rate as printed |
|---|---|
| Persistent disk | $0.25/GB per month |
| Bandwidth beyond included | $0.15 per GB |
| Hobby workspace | $0/month + compute; 5 GB bandwidth; 500 build min |
| Pro workspace | $25/month + compute; 25 GB bandwidth; 1K build min |
| Scale workspace | $499/month + compute; 1 TB bandwidth; 5K build min |
| Extra build minutes | $5 per 1K |

**Verbatim:** "Compute plans are set at a per-service basis, and billing is prorated to the second."

**Notes:**
- **Free web services:** 750 Free instance hours per month. They spin down after "15 minutes without receiving any inbound traffic".
- Shared vs dedicated CPU and billing while suspended are not stated.

### 7. Google Cloud Run
**URLs:**
- https://cloud.google.com/run/pricing (read with curl; WebFetch could not read it)
- https://docs.cloud.google.com/run/cud
- https://docs.cloud.google.com/run/docs/configuring/services/gpu
- https://docs.cloud.google.com/free/docs/free-cloud-features

**Rates** (us-central1, Tier 1, default/on-demand):

| item | rate as printed | unit |
|---|---|---|
| Instance-based: CPU | $0.000018 | per vCPU-second |
| Instance-based: memory | $0.000002 | per GiB-second |
| Instance-based free tier | 240,000 vCPU-s; 450,000 GiB-s | per month |
| Request-based: CPU active | $0.000024 | per vCPU-second |
| Request-based: CPU idle (min instance) | $0.0000025 | per vCPU-second |
| Request-based: memory active | $0.0000025 | per GiB-second |
| Request-based: memory idle (min instance) | $0.0000025 | per GiB-second |
| Requests | $0.40 | per 1,000,000 |
| Request-based free tier | 180,000 vCPU-s; 360,000 GiB-s; 2 million requests | per month |
| GPU NVIDIA L4 (non-zonal / zonal redundancy) | $0.0001867 / $0.0002909 | per second |
| GPU NVIDIA RTX PRO 6000 (non-zonal / zonal redundancy) | $0.00036522 / $0.00056913 | per second |
| Worker pools | $0.000011244 per vCPU-s; $0.000001235 per GiB-s | |
| CUDs, instance-based | 1-yr 28% ($0.00001494 vCPU-s); 3-yr 46% ($0.00000972) | |
| CUDs, request-based | 17% | |

**Verbatim:** "Cloud Run charges you only for the resources you use, rounded up to the nearest 100 millisecond." The table row reads "CPU (per vCPU-second) $0.000018".

**Notes:**
- **Instance-based billing** covers the whole instance lifetime, "with a minimum of 1 minute".
- **Idle instances:** "Idle instances that are not minimum instances are not charged" under request-based billing.
- **GPUs:** need instance-based billing. Minimums are 4 CPU / 16 GiB for L4 and 20 CPU / 80 GiB for RTX PRO 6000.
- **Egress:** billed at "Google Cloud networking pricing" (Premium Tier), with "1GiB free data transfer within North America per month". The per-GB rate is not on the page.

### 8. Azure Container Apps
**URLs:**
- https://azure.microsoft.com/en-us/pricing/details/container-apps/ (prices render as "$-")
- Rates from Microsoft's Retail Prices API: https://prices.azure.com/api/retail/prices?$filter=serviceName eq 'Azure Container Apps' and armRegionName eq 'eastus' (Count 20, USD)

| item | rate (API, eastus) | unit |
|---|---|---|
| Standard vCPU Active Usage | 0.000024 | 1 Second (per vCPU) |
| Standard vCPU Idle Usage | 0.000003 | 1 Second |
| Standard Memory Active Usage | 0.000003 | 1 GiB Second |
| Standard Memory Idle Usage | 0.000003 | 1 GiB Second |
| Standard Requests | 0.4 | 1M |
| Dedicated vCPU Usage | 0.057077 | 1 Hour |
| Dedicated Memory Usage | 0.004978 | 1 Hour (GiB) |
| Dedicated Plan Management | 0.1 | 1 Hour |
| Dedicated GPU Usage | 4.4076 | 1 Hour |
| Serverless GPU: NC T4 v3 | 0.000073 | 1 Second |
| Serverless GPU: NC A100 v4 | 0.000529 | 1 Second |
| Environment Management / Private Endpoint / Planned Maintenance | 0.1 each | 1 Hour |
| Dynamic Sessions | 0.03 | 1 Hour |
| Sandboxes Hot Storage | 0.12 (0.01 entry ends 2026-11-30) | 1 GiB/Month |
| Sandboxes Cold Storage | 0.026 (0.01 entry ends 2026-11-30) | 1 GiB/Month |

**Verbatim (page):** "Azure Container Apps consumption plan is billed based on per-second resource allocation and requests."

**Notes:**
- **Free grant:** "The first 180,000 vCPU-seconds, 360,000 GiB-seconds, and 2 million requests per subscription per month are free."
- **Idle:** "Idle usage is charged at a reduced rate when the application isn't processing any requests." A minimum replica count keeps replicas running in idle mode.
- **Management meter:** "Management (hour)" applies to the Dedicated plan, private endpoint and planned maintenance.
- No egress rate is on the page.

### 9. AWS App Runner
**URLs:**
- https://aws.amazon.com/apprunner/pricing/
- https://docs.aws.amazon.com/apprunner/latest/dg/apprunner-availability-change.html

| item | rate as printed | unit |
|---|---|---|
| Active vCPU | $0.064 | / vCPU-hour |
| Active memory | $0.007 | / GB-hour |
| Provisioned (idle) memory | $0.007 | / GB-hour |
| Tokyo rates | $0.081 / vCPU-hour; $0.009 / GB-hour | |

The base rates apply to N. Virginia, Ohio, Oregon and Ireland.

**Verbatim:** "The pricing of $0.007 / GB-hour and $0.064 / vCPU-hour is applicable for the following AWS Regions"

**Notes:**
- Billed per second, rounded up, with a one-minute vCPU minimum each time a provisioned instance starts processing requests.
- Automatic deployment and build fees are mentioned but no amount is printed.
- No free tier.
- **Availability:** "AWS App Runner is no longer open to new customers. Existing customers can continue to use the service as normal." AWS recommends ECS Express Mode.

### 10. DigitalOcean App Platform
**URLs:**
- https://www.digitalocean.com/pricing/app-platform (the Dedicated tab was not captured)
- https://docs.digitalocean.com/products/app-platform/details/pricing/

**Shared CPU** (per month, transfer included):

| vCPU / RAM | price | transfer |
|---|---|---|
| 1 / 512 MiB (fixed) | $5 | 50 GiB |
| 1 / 1 GiB (fixed) | $10 | 100 GiB |
| 1 / 1 GiB | $12 | 150 GiB |
| 1 / 2 GiB | $25 | 200 GiB |
| 2 / 4 GiB | $50 | 250 GiB |

**Dedicated CPU** (per month, transfer included):

| vCPU / RAM | price | transfer |
|---|---|---|
| 1 / 0.5 GiB | $29 | 100 GiB |
| 1 / 1 GiB | $34 | 200 GiB |
| 1 / 2 GiB | $39 | 300 GiB |
| 1 / 4 GiB | $49 | 400 GiB |
| 2 / 4 GiB | $78 | 500 GiB |
| 2 / 8 GiB | $98 | 600 GiB |
| 4 / 8 GiB | $156 | 700 GiB |
| 4 / 16 GiB | $196 | 800 GiB |
| 8 / 32 GiB | $392 | 900 GiB |

**Verbatim:** "Apps are billed by the second, with a one-minute minimum."

**Notes:**
- **Egress overage:** $0.02 per GiB, pooled per team.
- **Free tier:** 3 static-site apps only, then $3/app; containers need the paid tier.
- Autoscaling is offered only on dedicated sizes. A fixed shared CPU limits the app to one instance.
- **Other fees:** dedicated egress IP $25/mo; dev database $7/mo.
- No per-second rate, no storage price, and no scaled-down billing rule is printed.

### 11. Heroku (for reference)
**URLs:**
- https://www.heroku.com/pricing
- https://devcenter.heroku.com/articles/usage-and-billing

**Cedar dynos** (CPU shown as a compute multiplier, not vCPU):

| dyno | RAM | compute | price |
|---|---|---|---|
| Eco | 0.5 GB | | $5 for 1,000 dyno hours (~$0.005/hr) |
| Basic | 0.5 GB | | $7 (~$0.01/hr) |
| Standard-1X | 0.5 GB | 1x-4x | $25 (~$0.03/hr) |
| Standard-2X | 1 GB | 2x-8x | $50 (~$0.06/hr) |
| Performance-M | 2.5 GB | 12x | $250 (~$0.34/hr) |
| Performance-L | 14 GB | 50x | $500 (~$0.69/hr) |

**Fir dynos** (Private Space required):

| dyno | vCPU / RAM | price |
|---|---|---|
| Classic 2CPU-1GB | 2 / 1 GB | $50 |
| General Purpose 2CPU-4GB | 1* / 4 GB | $80 |
| General Purpose 2CPU-8GB | 2 / 8 GB | $160 |
| Compute 2CPU-4GB | 2 / 4 GB | $150 |
| Compute 4CPU-8GB | 4 / 8 GB | $300 |
| Memory 1CPU-8GB | 1 / 8 GB | $100 |

*The General Purpose 2CPU-4GB row prints 1 vCPU despite its name.

**Verbatim:** "Heroku prorates all costs to the second." A dyno scaled to 0 accrues nothing.

**Notes:**
- Performance, Private, Shield and Fir dynos are described as dedicated.
- The Eco plan is a flat monthly fee, "Personal accounts only".

---

### Not verified
1. **Fly.io:**
   - **GPUs:** availability and price are not on any Fly page I opened. A customer post on community.fly.io (secondary source, no staff reply) says "Fly.io GPUs will be fully deprecated as of July 31, 2026".
   - **Rendered docs:** the full per-second preset table was read from the docs source on GitHub, not the rendered page.
2. **Sprites:** maximum CPU/RAM per Sprite; prices of the Adventurer, Veteran, Champion, Legend and Epic plans.
3. **Northflank:**
   - Printed prices for 16 of 21 plans, including 1 vCPU / 1 GiB and 2 vCPU / 8 GiB. 2 vCPU / 2 GiB is not offered as a plan.
   - Shared vs dedicated CPU.
   - Whether GPU prices are per GPU and whether CPU/RAM are billed on top.
   - Billing while paused.
4. **Koyeb:** shared vs dedicated CPU; volume and snapshot price; billing while scaled to zero on paid plans; a 50 GiB volume (docs cap volumes at 10 GB).
5. **Render:** shared vs dedicated CPU; billing of paid services while suspended.
6. **Cloud Run:** egress per-GB rate (the page defers to networking pricing).
7. **Azure Container Apps:** rendered page values (blank); egress rate; rates come from the API for eastus only.
8. **AWS App Runner:** amounts of the automatic deployment and build fees.
9. **DigitalOcean:** per-second rates; storage price; billing when scaled down.
10. **Heroku:** egress price; Private Space / Heroku Enterprise fee needed for Fir; Eco sleep behaviour; vCPU counts for Cedar dynos.
11. **Railway:** shared vs dedicated CPU.

## N6. AWS billing rules

*A check of the AWS billing rules the report relies on. Returned 1 December 2026.*

1. **EC2 per-second billing: CONFIRMED.** On-Demand Linux is billed per second with a 60-second minimum. This also applies to Windows, RHEL and Ubuntu Pro. SUSE (SLES) is billed by the full hour.
   - URL: https://aws.amazon.com/ec2/pricing/on-demand/
   - Quote: "pay for compute capacity by the hour or second (minimum of 60 seconds)"
   - Also at https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/ec2-instance-lifecycle.html : "you're billed for each second, with a one-minute minimum, that you keep the instance running"

2. **Stopped instances: CONFIRMED.**
   - A stopped instance has no instance or data-transfer charge, but its EBS storage is still charged. An associated Elastic IP is also still charged.
   - Each start bills at least one minute.
   - Timing: AWS says only "a few minutes" for a stop and for a start.
   - Hibernate: you are billed while the instance is in the `stopping` state (a plain stop is not billed in that state). In `stopped` there is no instance charge, but EBS storage, including the saved RAM contents, is charged.
   - URLs and quotes:
     - https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/how-ec2-instance-stop-start-works.html : "You are not charged for usage or data transfer fees for a stopped instance. Charges are incurred to store Amazon EBS storage volumes." and "when the instance is stopped, you are charged for the associated Elastic IP addresses"
     - https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/Stop_Start.html : "It can take a few minutes for the instance to stop." / "It can take a few minutes for the instance to enter the running state."
     - https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/ec2-instance-lifecycle.html : "You are not charged for usage for a hibernated instance when it is in the stopped state, but you are charged while it is in the stopping state ... you are charged for the storage for any Amazon EBS volumes, including storage for the RAM data."

3. **Spot: CONFIRMED.**
   - Discount: up to 90% off On-Demand.
   - Notice: two minutes before interruption. With hibernation as the interruption behaviour, there is no two-minute lead.
   - Price changes: the Spot price is set per instance type per Availability Zone and adjusts gradually with long-term supply and demand.
   - URLs and quotes:
     - https://aws.amazon.com/ec2/spot/pricing/ : "Spot Instances are available at a discount of up to 90% off compared to On-Demand pricing."
     - https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/spot-instance-termination-notices.html : "a warning that is issued two minutes before Amazon EC2 stops or terminates your Spot Instance"
     - https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/using-spot-instances.html : "The Spot price of each instance type in each Availability Zone is set by Amazon EC2, and is adjusted gradually based on the long-term supply of and demand for Spot Instances."

4. **Savings Plans: CONFIRMED.**
   - Compute Savings Plans: up to 66% off. They apply to EC2 (any family, size, Region, OS or tenancy), Fargate and Lambda.
   - EC2 Instance Savings Plans: up to 72% off, tied to one instance family in one Region.
   - Terms: 1 or 3 years.
   - The same page says Spot is not covered, and Spot spend does not count toward a Compute Savings Plan commitment.
   - URLs and quotes:
     - https://docs.aws.amazon.com/savingsplans/latest/userguide/plan-types.html : "prices that are up to 66% off of On-Demand rates ... They also apply to your Fargate and Lambda usage." and "EC2 Instance Savings Plans provide savings up to 72% off On-Demand"
     - https://aws.amazon.com/savingsplans/compute-pricing/ : "for a 1 or 3 year term"

5. **Burstable T instances: baselines CONFIRMED; t3/t4g surcharge CONFIRMED; t3a surcharge NOT VERIFIED.**
   - Baseline per vCPU is the same for t3, t3a and t4g:

     | Size | vCPUs | Baseline per vCPU |
     |---|---|---|
     | micro | 2 | 10% |
     | small | 2 | 20% |
     | medium | 2 | 20% |
     | large | 2 | 30% |
     | xlarge | 4 | 40% |

   - Unlimited-mode surcharge: t3 (and t2) is $0.05 per vCPU-hour on Linux, RHEL and SLES, and $0.096 on Windows. t4g is $0.04 per vCPU-hour on Linux, RHEL and SLES.
   - The rate is the same for all sizes, for On-Demand, Spot and Reserved, and in all Regions.
   - t3a: it appears only in the section heading. No rate is given for it there, and the t3 product page doesn't give one either.
   - URLs and quotes:
     - https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/burstable-credits-baseline-concepts.html : table rows such as "t3.large | 36 | 864 | 2 | 30%"
     - https://aws.amazon.com/ec2/pricing/on-demand/ : "For T2 and T3 instances in Unlimited mode, CPU Credits are charged at:" "$0.05 per vCPU-Hour for Linux, RHEL and SLES" / "For T4g instances in Unlimited mode, CPU Credits are charged at $0.04 per vCPU-Hour for Linux, RHEL and SLES."

6. **Lambda: memory, CPU and free tier CONFIRMED; 15-minute timeout NOT VERIFIED (now 30 minutes); 1 ms partly confirmed.**
   - Memory: 128 MB to 10,240 MB in 1 MB steps. One vCPU at 1,769 MB.
   - Maximum vCPUs: up to 6. This comes only from the Dec 1, 2020 announcement; the current docs don't state a maximum.
   - Timeout: the docs now give a maximum of 1,800 s (30 minutes). The Lambda FAQ still says 15 minutes.
   - 1 ms: the pricing page's "rounded up to the nearest 1ms" sits in the Provisioned Concurrency section. The standard-function section doesn't restate it.
   - Free tier: 1 million requests and 400,000 GB-seconds per month.
   - URLs and quotes:
     - https://docs.aws.amazon.com/lambda/latest/dg/configuration-memory.html : "You can configure memory between 128 MB and 10,240 MB in 1-MB increments. At 1,769 MB, a function has the equivalent of one vCPU"
     - https://aws.amazon.com/about-aws/whats-new/2020/12/aws-lambda-supports-10gb-memory-6-vcpu-cores-lambda-functions/ : "customers now have access to up to 6 vCPUs"
     - https://docs.aws.amazon.com/lambda/latest/dg/configuration-timeout.html : "you can adjust this in increments of 1 second up to a maximum value of 1,800 seconds (30 minutes)"
     - https://aws.amazon.com/lambda/faqs/ : "An invocation can run for up to 15 minutes by default."
     - https://aws.amazon.com/lambda/pricing/ : "rounded up to the nearest 1ms" and "The free tier includes one million requests and 400,000 GB-seconds per month."

7. **Fargate: CONFIRMED.**
   - Billing: per second with a 1-minute minimum. Windows containers have a 5-minute minimum.
   - Memory per task size:

     | Task size | Memory range |
     |---|---|
     | 1 vCPU | 2–8 GB in 1 GB steps |
     | 2 vCPU | 4–16 GB in 1 GB steps |
     | 4 vCPU | 8–30 GB in 1 GB steps |

   - Storage: 20 GB of ephemeral storage by default; you pay only for storage you add beyond it.
   - Fargate Spot: up to 70% off the Fargate price, with a two-minute warning sent as an EventBridge event plus SIGTERM.
   - URLs and quotes:
     - https://aws.amazon.com/fargate/pricing/ : "Pricing is calculated per second with a 1-minute minimum." / "20 GB of ephemeral storage is available for all Fargate Tasks and Pods by default" / "you only pay for any additional storage that you configure" / "at up to a 70% discount off the regular Fargate price"
     - https://docs.aws.amazon.com/AmazonECS/latest/developerguide/fargate-tasks-services.html : "1024 (1 vCPU) | 2 GB, 3 GB, 4 GB, 5 GB, 6 GB, 7 GB, 8 GB"
     - https://docs.aws.amazon.com/AmazonECS/latest/developerguide/fargate-capacity-providers.html : "When AWS needs the capacity back, your tasks are interrupted with a two-minute warning."

8. **Data transfer out: 100 GB CONFIRMED; N. Virginia first-tier price NOT VERIFIED.**
   - The 100 GB a month is aggregated across all services and Regions except China and GovCloud.
   - The EC2 and S3 pricing pages load their rate tables by script, so no per-GB internet rate appears in the fetched text.
   - The only AWS pages that state it are examples set in US East (Ohio):
     - VPN pricing: "For the first 10TB, you pay at $0.09 per GB." / "For the next 40TB, you pay at $0.085 per GB."
     - VPC pricing (NAT Gateway example): "Data Transfer Out charge of $0.09 per GB."
   - URLs and quotes:
     - https://aws.amazon.com/ec2/pricing/on-demand/ : "AWS customers receive 100 GB of free data transfer out to the internet free each month" ... "aggregated across all AWS Services and Regions (except China and GovCloud)."
     - https://aws.amazon.com/vpn/pricing/
     - https://aws.amazon.com/vpc/pricing/

9. **Public IPv4: CONFIRMED, with one nuance.**
   - $0.005 per hour for an in-use address and the same for an idle one.
   - Billed in one-second increments with a 60-second minimum.
   - "In-use" means associated with a resource in a VPC. The page doesn't tie the charge to whether an instance is running. On a stop, the auto-assigned public IPv4 is released (item 2 page), while an Elastic IP stays and is charged.
   - URL: https://aws.amazon.com/vpc/pricing/
   - Quote: "Hourly charge for In-use Public IPv4 Address $0.005" / "The bill is calculated in one-second increments, with a minimum of 60 seconds."

10. **Capacity Blocks for ML: CONFIRMED.**
    - What they are: reservations of GPU instances (and Trainium) for a future date, for short ML workloads.
    - Duration: from 1 day in 1-day steps up to 14 days, then in 7-day steps up to 182 days.
    - Reservations can start up to 8 weeks ahead. Cancellations aren't allowed.
    - Price: paid up front at purchase, plus an operating-system fee while instances run. Savings Plans and Reserved Instance discounts don't apply.
    - URLs and quotes:
      - https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/ec2-capacity-blocks.html : "allow you to reserve GPU-based accelerated computing instances on a future date to support your short duration machine learning (ML) workloads"
      - https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/capacity-blocks-purchase.html : "1-day increments up to 14 days, and in 7-day increments up to 182 days"
      - https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/capacity-blocks-pricing-billing.html : "The price of the Capacity Block is charged up front at the time the reservation is made."

11. **Free tier for new accounts: CONFIRMED (credits, not free hours).**
    - $100 in credits at sign-up, plus up to $100 more for completing activities.
    - Lasts 6 months or until the credits run out, whichever comes first.
    - The EC2 docs list no 750-hour allowance.
    - Eligible EC2 types: t3.micro/small, t4g.micro/small, t8i.micro/small, t9g.micro/small, c7i-flex.large, m7i-flex.large.
    - URLs and quotes:
      - https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/ec2-free-tier-usage.html : "Receive USD $100 sign-up credit and earn up to $100 in additional credits." / "Your Free Tier lasts for 6 months from the date you created your account, or when your credits are used up, whichever happens first."
      - https://aws.amazon.com/free/ : "When you create a new AWS Free Tier account, you get $100 in credits immediately."

## N7. GPU rental clouds

*H100 and 24 GB card prices at GPU rental clouds. Returned 1 December 2026.*

### Table

| Provider | 4090 or closest 24 GB card, on-demand $/GPU-hr | Cheapest alternative (4090-class) | H100 on-demand $/GPU-hr | Cheapest alternative (H100) | Bundled vCPU / RAM | Billing granularity and minimum; storage and egress | URL opened |
|---|---|---|---|---|---|---|---|
| Runpod Pods | RTX 4090: Secure Cloud $0.89; Community Cloud $0.34 | Community $0.34. Other 24 GB cards: A5000 Community $0.16 (Secure $0.27), 3090 Community $0.22. No spot or savings plan is shown; reservations go through sales | H100 PCIe: Secure $2.89, Community from $1.99. H100 SXM: Secure $4.39, Community from $2.69 | H100 PCIe on Community Cloud, from $1.99 | 4090: 6 vCPU / 41 GB. H100 PCIe: 16 / 188 GB. H100 SXM: 20 / 125 GB | Per second, no commitment. Container disk $0.10/GB/mo. Volume $0.10/GB/mo while running, $0.20 while idle. Network storage $0.07/GB/mo (under 1 TB). Egress not mentioned | runpod.io/pricing |
| Runpod Serverless | 24 GB tier (L4, A5000, 3090, MIG 24GB): $0.75/hr. 4090 PRO: $1.34/hr. Derived per second: $0.000208/s and $0.000372/s | Flex workers pay the "Standard per-second rate". Active workers: "Discounts available through sales inquiry" (no figure) | 80 GB H100 PRO: $5.89/hr (derived $0.001636/s). 80 GB A100: $2.99/hr | Active-worker discount not published | Not stated | Billed per second, "rounded up to the nearest second" | runpod.io/pricing, runpod.io/product/serverless, docs.runpod.io/serverless/pricing |
| Vast.ai (marketplace) | RTX 4090, single-GPU rentable offers (64 offers in the snapshot): dph_total $0.069 to $0.614, median about $0.457 | Interruptible: minimum bid median about $0.389 (range $0.001 to $2.73) | H100 SXM, single-GPU offers (8 in the snapshot): $1.736 to $3.877, median about $2.34 | Interruptible: minimum bid $0.667 to $3.333, median about $1.70 | Set by each host. 4090 offers: 0 to 32 effective cores, about 7.6 to 129 GB RAM. H100 offers: 24 to 64 cores, about 109 to 129 GB RAM | Per second, "No minimum hours". Storage and bandwidth fees are not stated on the pricing page | vast.ai/pricing (billing only), plus the Vast offers API at console.vast.ai/api/v0/bundles |
| Lambda | No 4090. A10 (24 GB): $1.29. Quadro RTX 6000 (24 GB): $0.69 | None listed; reserved capacity is "Contact us" | 1x H100 SXM: $4.89. 1x H100 PCIe: $3.79 | 8x HGX H100: $4.59/GPU (4x $4.69, 2x $4.79). 1-Click Clusters: $5.54 to $6.16/GPU on 2-week to 1-year terms | A10: 30 vCPU / 226 GiB. H100 1x: 26 vCPU / 225 GiB (SXM 2.75 TiB SSD, PCIe 1 TiB) | One-minute increments, no minimum stated. Filesystems billed per GiB-month in one-hour increments (price not shown). No charge for ingress or egress. Plus sales tax/VAT | lambda.com/pricing, docs.lambda.com/public-cloud/billing/ |
| CoreWeave | No 24 GB card. Closest is L40 (48 GB), 8-GPU instance: $21.20/hr, derived $2.65/GPU | L40 spot: $7.52/hr, derived $0.94/GPU | HGX H100, 8-GPU instance only: $64.56/hr, derived $8.07/GPU. The page also shows "$8.07" as its single-GPU inference price | Spot $22.24/hr per instance, derived $2.78/GPU. Committed use: "up to 60% discounts" | H100 instance: 128 vCPU / 2,048 GB / 61.44 TB local disk | Billing increment not stated. Internet egress free. Public IP $4/mo. Distributed file storage $0.07/GB/mo | coreweave.com/pricing |
| Nebius | No 24 GB card. L40S (48 GB): from $1.55 (Intel CPU), from $1.82 (AMD CPU) | L40S preemptible from $0.74 (flat rate, not spot) | HGX H100: $4.50 | Preemptible from $0.79. This is a spot price that can change "as frequently as every 15 minutes". Commitments through sales | H100: 16 vCPU / 200 GB | Per second ("Billing unit: 1 second"). Network egress/ingress free. Block storage $0.053/GiB-mo. Prices exclude VAT | nebius.com/prices, docs.nebius.com/compute/resources/pricing |
| Crusoe | No 24 GB card. L40S (48 GB): $1.50, marked "No change" from Dec 1 (my mapping, see note) | No spot or reserved price listed | H100 HGX: $3.90 until now; $4.50 for new on-demand "starting Dec 1, 2026", which is today (my mapping, see note) | Spot and reserved: no figures ("Contact sales") | Not stated | "billed per-hour (or per-second) with no minimum commitment". No charge for ingress or egress. Persistent disk $0.08/GiB-mo | crusoe.ai/cloud/pricing |
| Together AI GPU Clusters | No 24 GB card | n/a | HGX H100: $3.99 on-demand | Preemptible $2.00. Reserved 3 to 30 days $3.69; 31 to 90 days $3.45 | Not stated | Billing and minimum not stated for clusters. Shared filesystem $0.16/GiB-mo. Egress not mentioned | together.ai/pricing |
| Hyperstack | No 24 GB card. A6000 (48 GB): $0.50. A4000 (16 GB): $0.15 | A6000 spot $0.40; reserved "starting from" $0.35 | H100 PCIe: $2.70. H100 NVLink: $2.80. H100 SXM: $3.84 | H100 PCIe spot $2.00. Reserved H100 from $1.75 | Maximum per GPU: H100 PCIe 28 pCPU / 180 GB; H100 SXM 24 / 240 GB | Per minute. Storage $0.000096774/GB/hr. Ingress and egress free | hyperstack.cloud/gpu-pricing |
| Verda (formerly DataCrunch) | No 24 GB card. RTX A6000 (48 GB): $0.933. RTX 6000 Ada (48 GB): $1.688 | A6000 spot $0.4665 | 1x H100 SXM5: $5.508/h, same per-GPU price for 1x to 8x | Spot $2.754/h. Long-term discounts from 2% (1 month) to 25% (2 years) off on-demand | H100: 30 vCPU / 120 GB, or 32 / 170 GB | Billing increment, minimum and egress not stated. NVMe storage $0.20/GiB-mo | verda.com/pricing, verda.com/gpu-instances (datacrunch.io redirects to verda.com) |
| TensorDock (marketplace) | RTX 4090: "From $0.35/hr" | No spot price shown | H100 SXM5: "From $2.25/hr" | No spot price shown; reserved through the contact form | Not stated | Granularity not stated. "Start with just $5". "no ingress/egress fees" | tensordock.com |
| Salad | RTX 4090: High priority $0.440 | Lowest (Batch) $0.160; Low $0.253; Medium $0.347. Medium and Low can be preempted. RTX 3090 Lowest $0.090 | No H100 listed | n/a | vCPU and RAM included "at no additional charge" (amounts not stated) | Per second, "no minimum commitment". Storage and egress not mentioned | salad.com/pricing |
| Thunder Compute | No 24 GB card. RTX A6000 (48 GB): $0.35/hr | None; instances are "never preempted" | H100 SXM: $3.20/hr | Sandboxes $2.95/GPU-hr. Reserved "at a lower rate" (no figure) | H100: 4 vCPU included (16 max), 32 to 128 GB RAM. A6000: 6 vCPU included (8 max), 48 to 64 GB. Extra vCPU $0.04/hr | Per minute (sandboxes per second). Disk $0.219/GB/mo after the first 100 GB per GPU. Egress $0.00/GB | thundercompute.com/pricing |
| DigitalOcean GPU Droplets | No 24 GB card. RTX 4000 Ada (20 GB): $0.76 | None listed | HGX H100: $4.41/GPU/hour, 1 or 8 GPUs per droplet | 12-month reserved: $3.26/GPU/hour | H100: 20 vCPU / 240 GiB, 720 GiB boot plus 5 TiB scratch, 15,000 GiB transfer. RTX 4000 Ada: 8 vCPU / 32 GiB, 10,000 GiB transfer | Per second with a 5-minute minimum. Powered-off droplets are still billed. Overage rate not on the page | digitalocean.com/pricing/gpu-droplets |
| Vultr | No 24 GB plan in the public plans API. Closest is an L40S (48 GB) VM: $1.671/hr | Not verified | H100 only as an 8x bare-metal plan: $23.92/hr, derived $2.99/GPU | Not verified | 8x H100 bare metal: 112 cores / 224 threads, about 2 TB RAM. L40S VM: 16 vCPU / 180 GB | Hourly, on a "730-hour monthly model" | vultr.com/pricing returned 403. Figures from api.vultr.com/v2/plans and /v2/plans-metal, and docs.vultr.com |
| Scaleway (EUR, before tax) | L4-1-24G: EUR 0.79/hour | Not verified | H100-1-80G (PCIe): EUR 0.047775/min, derived EUR 2.87/hr. H100-SXM-2-80G: EUR 0.11033/min, derived EUR 3.31/GPU-hr | Not verified | L4-1-24G: 8 vCPU / 48 GB. H100-1-80G: 24 vCPU / 240 GiB | The catalogue prices instances per minute. Egress not verified | scaleway.com/en/pricing/gpu/ (L4 only; H100 shows "Not available in this zone"). H100 from api.scaleway.com product catalogue, zone fr-par-2 |
| Paperspace (optional) | P6000 (24 GB): $1.10/hr. A5000: $1.38 (the page gives no VRAM for it) | None listed | H100: "$5.95/hour under our special promo price" | $2.24/hr with a 3-year commitment | H100: 20 vCPU / 256 GB | "billed per hour". Powered-off machines pay storage only. "Free unlimited bandwidth" | paperspace.com/pricing |
| Voltage Park (optional) | n/a | n/a | "rent one H100 GPU for 1 hour starting at $1.99 without a contract". Its on-demand tiers say "Contact for pricing" | Reserve: "Contact for pricing" | Not stated | Ethernet on-demand: 1 to 1016 GPUs. "No hidden ingress, egress or support costs" | voltagepark.com/pricing |

### Verbatim quotes and notes

- **Runpod:** "Runpod rents the H100 PCIe at $2.89/hr on Secure Cloud, or from $1.99/hr on Community Cloud," and the same FAQ gives "Runpod rents the H100 SXM at $4.39/hr on Secure Cloud, or from $2.69/hr on Community Cloud," Each answer ends "billed per second with no commitment." For the 4090, from the page's structured data: "Community Cloud $0.34/hr, Secure Cloud $0.89/hr." Serverless: "80 GB H100 PRO Extreme throughput for big models. $ 5.89 /hr". The page has a per-second toggle, but only hourly figures came through.
- **Vast.ai:** The pricing page and the per-GPU pages show no prices in fetched text ("No current offers"). The only quote available is "Pay only for what you use, down to the second. No minimum hours, no rounding up, no surprise charges." The ranges and medians in the table come from my one-time snapshot of Vast's public offers API: single-GPU, rentable, on-demand offers sorted by dph_total. The marketplace changes by the minute.
- **Lambda:** "NVIDIA H100 SXM | 80 GB | 26 | 225 GiB | 2.75 TiB SSD | $4.89". From the billing docs: "ODC prices instances by hourly usage and bills in one-minute increments."
- **CoreWeave:** "NVIDIA HGX H100", 8, 80, 128, 2,048, 61.44, "$64.56", "$22.24", "$8.07". The page footnote says the single-GPU price "is exclusively applicable to the CoreWeave inference platform customers."
- **Nebius:** "NVIDIA HGX H100" | "16" | "200" | "from $0.79" | "$4.50". The columns are labelled "Preemptible, GPU-hour" and "On-demand, GPU-hour".
- **Crusoe:** The page flattens the price table into one list of numbers with no row labels. I lined the values up with the 12 GPU rows in order, which puts H100 at $3.90 now and $4.50 under "New on-demand (starting Dec 1, 2026)", and L40S at $1.50 with "No change". A third-party page agrees and is a secondary source only (markaicode.com/pricing/crusoe-pricing, checked 2026-11-16): "An H100 goes from $3.90 to $4.50 an hour". Separate product: "Self-Serve Deployments" H100 is $5.50/GPU-hr now and $6.30 from Dec 1, 2026.
- **Together AI:** "| NVIDIA HGX H100 | $2.00 Checking… | $3.99 Checking… | $3.69 | $3.45 | Request Capacity |". The page states: "All prices are per GPU per hour."
- **Hyperstack:** "NVIDIA H100 | 80 | 28 | 180 | $2.70". Spot table: "NVIDIA H100 PCIe | $2.00".
- **Verda:** "| 1x H100 SXM5 80GB | 30 | 120 GB | 80 GB | $5.508/h | $2.754/h |". The page does not say whether prices include VAT.
- **TensorDock:** H100 SXM5 "From $2.25/hr"; RTX 4090 "From $0.35/hr".
- **Salad:** "| RTX 4090 | 24 GB | $0.440 | $0.347 | $0.253 | $0.160 | $116.80 |". Columns: High, Medium, Low, Lowest, $/mo at Lowest. "Billing is per second while an instance is in the running state."
- **Thunder Compute:** "H100 SXM | 80 GB | 4 included · 16 max | 32–128 GB | 100–500 GB | $3.20/hr". FAQ: "Instances, including extra vCPUs and disk, are billed per minute only while running."
- **DigitalOcean:** "$4.41/GPU/hour". Reserved: "$3.26/GPU/hour", with "Reserve via a contractual commitment of 12 months." Billing: "GPU Droplets are billed per second with a 5-minute minimum billing period."
- **Vultr:** From the plans API: "vbm-112c-2048gb-8-h100-gpu", gpu_count 8, monthly_cost 16074.24, hourly_cost 23.92. Vultr's own product pages returned 403, so I could not check the "$2.30/GPU/hour" H100 VM figure that search snippets show.
- **Scaleway:** The pricing page shows "L4-1-24G … €0.79 /HOUR" and "Prices before tax". The product catalogue lists H100-1-80G (1 x H100-PCIe, 24 vCPU, 240 GiB) at EUR 0.047775 per minute.
- **Paperspace:** "$2.24/hour pricing is for a 3-year commitment. On-demand pricing for H100 is $5.95/hour under our special promo price." The page also shows a separate "$3.09/hour" H100 card whose listed specs name an A100, so that page contradicts itself.
- **Voltage Park:** "You can rent one H100 GPU for 1 hour starting at $1.99 without a contract."

### Not verified

- **Runpod:** separate per-second rates for Serverless flex versus active workers (only hourly figures and "Standard per-second rate" are published, and the active discount is sales-only); spot pricing for Pods (none on the page); egress fees.
- **Vast.ai:** a median or range published by Vast itself (the page renders no prices in fetched text); storage and bandwidth fees.
- **Lambda:** filesystem price per GiB.
- **CoreWeave:** billing granularity.
- **Crusoe:** the exact row-to-price mapping on its own page (inferred, as noted above); vCPU and RAM per GPU; spot and reserved prices.
- **Together AI:** vCPU and RAM, billing granularity, minimum cluster size, egress.
- **Hyperstack:** spot conditions.
- **Verda:** billing granularity, minimum, egress, VAT treatment.
- **TensorDock:** spot prices, vCPU and RAM, billing granularity, storage price.
- **Salad:** H100 (not offered on the page); amount of vCPU and RAM per GPU; storage; egress.
- **Thunder Compute:** reserved price.
- **DigitalOcean:** reserved price for the RTX 4000 Ada; egress overage rate.
- **Vultr:** the official pricing and product pages (403); an H100 cloud VM price; a 24 GB-class GPU price; spot or reserved prices; egress.
- **Scaleway:** H100 and L40S prices on the pricing page itself (they show "Not available in this zone"; my H100 figures come from the product catalogue API); savings plans; egress.
- **No 24 GB card on the page:** CoreWeave, Nebius, Crusoe, Together AI, Hyperstack, Verda, Thunder Compute and DigitalOcean list no 24 GB GPU, so the closest card is named in the table instead.
- **Optional providers:**
  - SF Compute: no list price on sfcompute.com or its docs, which show only example rates.
  - Fluidstack: the pricing page returned HTTP 429.
  - OVHcloud: both pricing URLs hit a redirect loop.

## N8. Serverless and hyperscaler GPUs

*GPU prices at serverless platforms and at AWS, Azure, Google and Oracle. Returned 1 December 2026.*

The Google Cloud pricing pages load their prices with JavaScript, so WebFetch got an empty page. For those I downloaded the server's own HTML with curl and searched it. The figures are still Google's own.

### Part 1: serverless and inference platforms

| Provider | H100 rate as printed | H100 $/hr | 24 GB card (named): rate as printed | $/hr | CPU and RAM | Idle and scale-to-zero; plan fee | URL opened |
|---|---|---|---|---|---|---|---|
| Runpod Serverless | "H100 PRO … $ 5.89 /hr". Only hourly figures appear. There is no flex/active split and no per-second number. | 5.89 (≈$0.001636/s) | RTX 4090 ("4090 PRO") $1.34/hr; L4/A5000/3090 $0.75/hr | 1.34 / 0.75 | Not stated | Flex workers scale to zero. A worker is billed from start until it fully stops, rounded up to the second, and that includes cold start and the idle timeout (default 5 s). Active workers carry discounts that are "through sales", with no figures. No plan fee is shown. Default spend limit is $80/hr. | runpod.io/pricing; runpod.io/product/serverless; docs.runpod.io/serverless/pricing |
| Koyeb | $0.000694/s and $2.50/hr | 2.50 | L4 (24 GB) $0.000194/s and $0.70/hr | 0.70 | Included. The H100 instance comes with 15 vCPU and 180 GB RAM; the L4 with 15 vCPU and 44 GB. | Scale-to-zero works on GPU instances (public preview). Deep Sleep is the default state, and billing while asleep is not stated. Plans: Pro $29/mo (includes $10 of compute), Scale $299/mo (includes $100), Enterprise from $1000/mo. | koyeb.com/pricing; koyeb.com/docs/reference/instances; koyeb.com/docs/run-and-scale/scale-to-zero |
| Northflank | "$2.74/ hour". The H100 is offered only as 8× per container. | 2.74 per GPU | L4 $0.80/hour (1/2/4/8×). No A10G or 4090 is listed. | 0.80 | The pricing page does not say. Northflank's own blog says "including the GPU and its attached CPU and RAM". Separate CPU rates exist: $0.01667/vCPU-hr and $0.00833/GB-hr. | Billed per second. Scale-to-zero is not stated. Sandbox is free; pay-as-you-go has no plan fee. | northflank.com/pricing; northflank.com/blog/best-cloud-providers-for-nvidia-h100-gpus |
| Cerebrium | "$0.000944/s" | ≈3.40 | A10 $0.000306/s; L4 $0.000222/s. The page does not state their VRAM. | ≈1.10 / ≈0.80 | Billed on top: CPU $0.00000655/vCPU/s, memory $0.00000222/GB/s | "you only pay for compute while your workload is processing requests." Hobby plan is free; Standard is $100/mo plus compute. | cerebrium.ai/pricing |
| Baseten | $0.10833 per minute, "Approx / hour $6.50" | 6.50 | L4 $0.01414/min (4 vCPU, 16 GiB); A10G $0.02012/min (4 vCPU, 16 GiB) | 0.85 / 1.21 | Bundled into the instance. The H100 instance has 16 vCPU and 118 GiB (docs). | Billing increment and scale-to-zero are not stated. No plan fee. | baseten.co/pricing; docs.baseten.co/performance/instances |
| Replicate | $0.001525/sec and $5.49/hr | 5.49 | No 24 GB card listed. Nearest: T4 (16 GB) $0.000225/s, $0.81/hr; L40S (48 GB) $3.51/hr | 0.81 (T4) | Included. The H100 comes with 13 CPU and 144 GB RAM. | Public models are billed for processing time only. Private models are billed for all online time, including setup and idle. No plan fee. | replicate.com/pricing |
| fal | List price $4.50/h ($0.00125/s). A second column, "As low as", shows $2.49/h, with no definition. | 4.50 | No 24 GB card listed. Smallest is RTX PRO 6000 (96 GB) at $4.00/h | n/a | Not stated | Billed while a runner is in setup, idle (keep_alive), running, draining or terminating. Waiting for scheduling and pulling the image are not billed. No plan fee. | fal.ai/pricing |
| Google Cloud Run | No H100. Only L4 and RTX PRO 6000 are offered. | n/a | L4: $0.0001867/s without zonal redundancy, $0.0002909/s with it (instance-based billing, default region on the page, Iowa us-central1) | ≈0.672 / ≈1.047 | Billed on top: $0.000018/vCPU-s and $0.000002/GiB-s. An L4 needs at least 4 vCPU and 16 GiB, which makes ≈$1.05/hr in total. | GPU needs instance-based billing. Services scale to zero. Minimum instances are charged in full even when idle; other idle instances are not charged. There is a free tier for CPU and RAM. | cloud.google.com/run/pricing; docs.cloud.google.com/run/docs/configuring/services/gpu |
| Hugging Face Inference Endpoints | GCP nvidia-h100 x1 at $10/hr. There is no H100 on AWS. | 10.00 | L4: AWS $0.80, GCP $0.70; A10G (AWS) $1.00 | 0.80 / 0.70 / 1.00 | Instance price. The table gives no vCPU count. | Shown hourly but metered per minute while initializing or running. Minimum replicas are billed. PRO plan $9/mo; Team $20/user/mo. | huggingface.co/pricing; huggingface.co/docs/inference-endpoints/pricing |
| Hugging Face Spaces | H100 "(removed December 2025)" | n/a | 1x L4 $0.80/hr (8 vCPU, 30 GB); A10G small $1.00/hr (4 vCPU, 15 GB) | 0.80 / 1.00 | Included | Billed per minute while Starting or Running. A paid Space never sleeps unless you set a sleep time, and sleeping or paused time is not billed. | huggingface.co/docs/hub/spaces-gpus |
| Lightning AI | "H100 80 GB $5.45/hr". A different block on the page, with no label, shows $5.82/hr. | 5.45 | L4 (24 GB) $0.79/hr. Other unlabeled blocks show $1.19, $1.20 and $1.25. | 0.79 | Not stated | "Billed by the second." Auto-sleep is listed with no timeout given. Free plan $0; Pro $50/mo (shown as $20/mo annual); Teams $140/user/mo. | lightning.ai/pricing |

### Part 2: hyperscaler GPU instances (AWS on-demand and Spot skipped, as asked)

| Provider | Instance | GPUs | On-demand $/hr | $/GPU-hr | Spot $/hr | Committed price | URL opened |
|---|---|---|---|---|---|---|---|
| AWS Capacity Blocks | p5.4xlarge | 1 H100 | n/a | 5.970 | n/a | Capacity Block $5.970/hr in N. Virginia, Ohio and Oregon. The page says prices are "scheduled to be updated next in January, 2027". | aws.amazon.com/ec2/capacityblocks/pricing/ |
| AWS Capacity Blocks | p5.48xlarge | 8 H100 | n/a | 5.970 | n/a | Capacity Block $47.757/hr, same three regions | same |
| Google Cloud | a3-highgpu-1g | 1 H100 | Not verified: the page prints no 1g on-demand row | — | 6.587557589 | — | cloud.google.com/spot-vms/pricing |
| Google Cloud | a3-highgpu-8g | 8 H100 | 88.490000119 | ≈11.06 | 52.700460712 (≈6.59 per GPU) | 1-year CUD $61.383674231 (≈7.67/GPU); 3-year CUD $38.864383195 (≈4.86/GPU); DWS Flex-start $38.32 (≈4.79/GPU); DWS Calendar $41.60 (≈5.20/GPU) | cloud.google.com/products/compute/pricing/accelerator-optimized (where compute/gpus-pricing now redirects) |
| Google Cloud | g2-standard-4 | 1 L4 | 0.706832276 | 0.707 | 0.423016 | Flexible CUD $0.558397485 (1-year) and $0.402894397 (3-year); resource CUD $0.445304335 (1-year) and $0.318074524 (3-year) | same two pages |
| Azure, East US, Linux | Standard_NC40ads_H100_v5 | 1 H100 | 6.98 | 6.98 | 1.56003 from 2026-12-01 (it was 1.418336 to 2026-11-30); Low Priority 1.396 | 1-year reservation $45,859 for the term (≈5.235/hr); 3-year $100,889 (≈3.839/hr) | prices.azure.com API |
| Azure, East US, Linux | Standard_NC4as_T4_v3 | 1 T4 | 0.526 | 0.526 | 0.180418 from 2026-12-01 | 1-year $2,709 (≈0.309/hr); 3-year $5,198 (≈0.198/hr) | prices.azure.com API |
| Azure, East US, Linux | Standard_NV36ads_A10_v5 | 1 A10 | 3.20 | 3.20 | 0.59136 | 1-year $17,940 (≈2.048/hr); 3-year $37,002 (≈1.408/hr) | prices.azure.com API |
| Oracle | BM.GPU.H100.8 | 8 H100 | ≈80.00 | 10.00 | Not checked | Not checked | oracle.com/cloud/price-list/ (part number B98415); apexapps.oracle.com/pls/apex/cetools/api/v1/products/?partNumber=B98415&currencyCode=USD |

- **Google Cloud region:** I read the default region in the downloaded page HTML. The region selector lists Iowa (us-central1) first, so I take that as the region. The page does not say so explicitly.
- **Azure reservation prices:** The API returns a total for the whole term even though its unit says "1 Hour". I divided by 8,760 hours (1 year) or 26,280 hours (3 years) to get the hourly figures.

### Part 3: aggregator cross-check (secondary source: getdeploying.com, "Last updated: December 1, 2026")

- **H100:**
  - Lowest on-demand: $1.80/GPU-hr from HyperAI, which the site marks as not verified in stock.
  - Lowest in-stock: $2.30 from Lium (1x PCIe).
  - Median on-demand: $3.91/GPU-hr across 46 providers. The site says the median rose about 17% over 90 days.
  - Hyperscaler rows it lists: AWS p5.4xlarge $6.88, Azure 1x NVL $6.98, Google Cloud a3-highgpu $11.07, Oracle $10.00.
- **RTX 4090:**
  - Lowest on-demand: $0.15/GPU-hr from Packet·ai (in stock).
  - Median: $0.47/GPU-hr.
  - Next lowest: Theta EdgeCloud $0.27, OpenRelay $0.35, GPU.ai $0.37, Lium $0.38. Novita lists $0.33 but out of stock. Runpod's lowest listed rate is $0.89.

### Verbatim H100 quotes

- **Runpod:** "80 GB H100 PRO Extreme throughput for big models. $ 5.89 /hr"
- **Koyeb (docs):** "| `gpu-nvidia-h100` | 80 GB | 15 | 180 GB | $0.000694 | $2.50 | $1860 |"
- **Koyeb (pricing page):** "H100 80GB VRAM 15 180GB 320GB $2.50 /hr"
- **Northflank:** "NVIDIAH10080 GB VRAM | 80 GB | 8× | $2.74/ hour"
- **Cerebrium:** "H100$0.000944/s"
- **Baseten:** "GPUH100 Memory80 GiB VRAM Per Minute$0.10833 Approx / hour$6.50"
- **Replicate:** "Nvidia H100 GPU" / "gpu-h100" / "$ 0.001525 /sec" / "$ 5.49 /hr"
- **fal:** "| H100 | 80GB | $4.50/h ($0.00125/s) | $2.49/h ($0.000692/s) |"
- **Cloud Run** (no H100; the L4 row instead): "GPU Type NVIDIA L4 non-zonal redundancy (per Second) $0.0001867"
- **Hugging Face Inference Endpoints:** "| gcp | nvidia-h100 | x1 | $10 | 1 | 80 GB | NVIDIA H100 |"
- **Hugging Face Spaces:** "~~Nvidia H100~~ *(removed December 2025)*"
- **Lightning AI:** "H10080 GB$5.45/hr"
- **AWS Capacity Blocks:** "| p5.4xlarge | US East (N. Virginia) | $5.970 USD ($5.970 USD) | 1 x H100 |"
- **Google Cloud (on-demand):** "A3 High a3-highgpu-8g Nvidia H100 GPUs: 8 vCPUs: 208 Memory: 1,871GB SSD: 6,000 GiB $88.490000119 / 1 hour"
- **Google Cloud (Spot):** "a3-highgpu-1g Nvidia H100 GPU: 1 vCPUs: 26 Memory: 234 GiB SSD: 750 GiB $6.587557589 / 1 hour"
- **Azure:** {"skuName": "NC40adsH100v5", "productName": "Virtual Machines NCadsH100v5 Series", "type": "Consumption", "retailPrice": 6.98, "unitOfMeasure": "1 Hour"}
- **Oracle:** {"partNumber": "B98415", "displayName": "Oracle Cloud Infrastructure - Compute - GPU - H100", "metricName": "GPU Per Hour", ... "model": "PAYG_AS_YOU_GO", "value": 10}. The model field reads exactly "PAY_AS_YOU_GO" in the API response.

### Not verified

1. **Runpod:** active-worker rates (not published; sales only), per-second figures, and whether CPU and RAM are included.
2. **Northflank:** whether the $2.74 includes CPU and RAM. The pricing page is silent; only Northflank's blog says it does. The pricing page also offers no single H100.
3. **Baseten:** the billing increment and scale-to-zero behaviour.
4. **fal:** what the "As low as" column means; whether CPU and RAM are included; any 24 GB card.
5. **Replicate:** no 24 GB card.
6. **Cerebrium:** the VRAM of its A10 and L4 (not on the page); hourly figures are not printed.
7. **Cloud Run:** has no H100; I did not extract Tier 2 GPU prices.
8. **Hugging Face:** no H100 on AWS Endpoints; Spaces no longer offers H100.
9. **Lightning AI:** what each of its unlabeled price blocks means (the $5.45 versus $5.82 H100), whether CPU and RAM are included, and interruptible prices.
10. **Koyeb:** billing while in Deep Sleep.
11. **Google Cloud:**
    - a3-highgpu-1g on-demand price (not printed).
    - The region of the static tables (us-central1 is assumed).
12. **Azure:** that NC40ads_H100_v5 is the H100 NVL. Only getdeploying labels it "1x NVL".
13. **Oracle:**
    - The price-list page loads its prices with JavaScript, so the $10 comes from Oracle's public price-list API, using the part number the page's markup gives.
    - I did not check Spot/preemptible or committed prices.

## N9. VM clouds

*Prices of low-cost VM plans. Returned 1 December 2026.*

All figures below come from pages or official APIs I opened today. "Computed" marks arithmetic I did on unit prices the source gave. Spot prices exist only for Oracle, GCP and Azure; none of the other providers' pages I opened show a spot or preemptible product. Several marketing pages refuse automated fetches, so I used the provider's own public price APIs where they exist: Vultr, OVHcloud, Scaleway, Oracle and Azure.

---

### 1. Hetzner Cloud (prices in EUR, excl. VAT; no USD prices shown)

**Opened:**
- hetzner.com/cloud/, /cloud/cost-optimized, /cloud/regular-performance, /cloud/general-purpose, /cloud/block-storage
- docs.hetzner.com/cloud/servers/overview/, /cloud/billing/faq/, /cloud/volumes/overview
- Pressroom posts: statement-price-adjustment, standardization-and-price-adjustment-of-our-server-products, price-reduction-cloud-servers-in-helsinki-now-15-percent-cheaper

**Plan lines:**
- **CX** (Cost-Optimized): shared vCPU, Intel/AMD x86. EU only (NBG1/HEL1/FSN).
- **CAX** (Cost-Optimized): shared vCPU, Ampere Arm. EU only.
- **CPX** (Regular Performance): shared vCPU, AMD. New 2-suffix names in the EU; old names (CPX11/21/31) remain at US sites.
- **CCX** (General Purpose): dedicated vCPU, AMD.
- All disks are NVMe and included.

**Availability as the pages show it:**
- Every CX and CAX plan is marked "not available".
- Every Regular Performance create button reads "This product is currently unavailable. Please check back later."

| Shape | Plan | vCPU / RAM / disk | Hourly | Monthly cap |
|---|---|---|---|---|
| A (EU) | CPX02 | 1 shared / 1 GB / 20 GB | €0.0088 | €5.49 HEL1; €6.49 FSN1/NBG1 |
| B, C (EU) | CX23 | 2 shared / 4 GB / 40 GB | €0.0096 | €5.99 (not available) |
| B, C (EU, Arm) | CAX11 | 2 / 4 GB / 40 GB | €0.0104 | €6.49 (not available) |
| B, C (EU) | CPX22 | 2 shared / 4 GB / 80 GB | €0.0272 | €16.99 HEL1; €19.99 FSN1/NBG1 |
| D, E (EU) | CX33 | 4 shared / 8 GB / 80 GB | €0.0144 | €8.99 (not available) |
| D, E (EU, Arm) | CAX21 | 4 / 8 GB / 80 GB | €0.0176 | €10.99 (not available) |
| D, E (EU) | CPX32 | 4 shared / 8 GB / 160 GB | €0.0489 | €30.49 HEL1; €35.99 FSN1/NBG1 |
| D (EU, dedicated) | CCX13 | 2 dedicated / 8 GB / 80 GB | €0.0593 | €36.99 HEL1; €43.49 NBG1 |
| A, B (US) | CPX11 | 2 shared / 2 GB / 40 GB | €0.0288 | €17.99 at ASH and HIL |
| C (US) | CPX21 | 3 shared / 4 GB / 80 GB | €0.0521 | €32.49 |
| D (US) | CCX13 | 2 dedicated / 8 GB / 80 GB | not shown for US | €43.99 at ASH and HIL |
| E (US) | CPX31 | 4 shared / 8 GB / 160 GB | €0.1009 | €62.99 |

**Notes:**
- **Billing:** hourly, rounded up. "Your server's bill will never exceed its monthly price cap."
- **Powered-off servers are billed.** Docs: "Yes, you pay for a server that has completed the creation process for as long as it exists."
- **Included traffic:**
  - EU: 20 TB.
  - US: CPX 1–3 TB; CCX13 1 TB.
  - Singapore: 0.5–5 TB.
- **Traffic overage:** the page text reads "€ 1.00 per hour" per extra TB (EU and US) and "€ 7.40 per hour" (Singapore). That is the page's wording; the docs say overage is billed in 100 MB blocks.
- **IPv4:** product tables say "Price incl. IPv4". Docs: "We charge an additional cost of € 0.50/month (excl. VAT) for our Primary IPs of type IPv4."
- **2026 price changes:**
  - Statement dated 23 Feb 2026: "The price changes take effect on 1 April 2026 and are for both new orders and existing products."
  - Notice dated 27 May 2026: an adjustment effective 15 June 2026 for new orders and rescales; "Existing server contracts will keep their terms."
  - Notice dated 10 Nov 2026: "Starting 10 November 2026, we are reducing prices for cloud servers at our Helsinki (HEL1) location by 15 percent for new orders and rescales" (CPX and CCX).

**Verbatim:** "starting from max/mo. € 5.99 per month, excl. VAT" (Cost-Optimized, hetzner.com/cloud/)

---

### 2. DigitalOcean Droplets

**Opened:** digitalocean.com/pricing/droplets, docs.digitalocean.com/products/droplets/details/pricing/, digitalocean.com/pricing/volumes

All plans below are Basic Regular: shared vCPU, x86, SSD included.

| Shape | Plan | vCPU / RAM / disk / transfer | Hourly | Monthly |
|---|---|---|---|---|
| A | Basic | 1 / 1 GiB / 25 GiB / 1,000 GiB | $0.00893 | $6.00 |
| B | Basic | 2 / 2 GiB / 60 GiB / 3,000 GiB | $0.02679 | $18.00 |
| C | Basic | 2 / 4 GiB / 80 GiB / 4,000 GiB | $0.03571 | $24.00 |
| D, E | Basic | 4 / 8 GiB / 160 GiB / 5,000 GiB | $0.07143 | $48.00 |
| D (dedicated) | General Purpose | 2 / 8 GiB / 25 GiB | $0.09375 | $63.00 |

**Notes:**
- **Billing:** "billed per second with a minimum charge of 60 seconds or $0.01, whichever is higher."
- **Monthly cap:** "Usage is capped at 672 hours (28 days) per month."
- **Powered-off Droplets are billed:** "You are still billed for bundled-plan CPU Droplets that are powered off."
- **Overage:** "Additional outbound transfer is billed at $0.01 per GiB."
- **Block storage (Volumes):** 100 GiB costs $10.00/mo, which is $0.10/GiB (computed).
- **IPv4:** included in bundled plans. For v5 Droplets it is billed separately, with "The introductory line-item price is currently $0.00/hour, but is subject to change."
- **New v5 Droplets** (5th Gen AMD EPYC) are priced per resource and not capped. One example row: "2vCPUs | $0.0560/hr | 4GB | $0.0162/hr | 50GB | $0.006850/hr | $0.07902/hr".
- No spot product.

**Verbatim:** "| 1 GiB | 1 vCPU | 1,000 GiB | 25 GiB | $0.00893 | $6.00 |"

---

### 3. Vultr

**Opened:** vultr.com/pricing/ returned 403. Used the official public API api.vultr.com/v2/plans, plus docs.vultr.com billing pages (bandwidth overage, how am I billed, stopped instances). Every plan below is available at ewr (New Jersey).

| Shape | Plan (API id) | vCPU / RAM / disk / bandwidth | Hourly | Monthly |
|---|---|---|---|---|
| A | vc2-1c-1gb (Regular, Intel) | 1 / 1 GB / 25 GB / 1 TB | $0.007 | $5 |
| B | vc2-2c-2gb | 2 / 2 GB / 65 GB / 3 TB | $0.021 | $15 |
| C | vc2-2c-4gb | 2 / 4 GB / 80 GB / 3 TB | $0.027 | $20 |
| D, E | vc2-4c-8gb | 4 / 8 GB / 160 GB / 4 TB | $0.055 | $40 |
| D (2 vCPU exact) | vx1-g-2c-8g (AMD) | 2 / 8 GB / disk 1 | $0.06 | $43.8 |
| D (2 vCPU exact) | voc-g-2c-8gb-50s-amd (Optimized, dedicated) | 2 / 8 GB / 50 GB | $0.082 | $60 |

- AMD/Intel High Performance plans cost $6, $18, $24 and $48 for the same shapes.
- An IPv6-only vc2-1c-0.5gb-v6 costs $2.5/mo.

**Notes:**
- **Billing:** "Vultr bills all servers on an hourly basis."
  - Cloud Compute is "Billed up to 672 hours per month".
  - VX1 uses a "730-hour monthly model".
  - The "minimum billing unit is one hour".
- **Stopped instances are billed:** "Stopping a server does not suspend billing."
- **Overage:** "Bandwidth usage exceeding your plan's allocated quota is billed at an overage rate of $0.01 per GB."
- No spot product.

**Verbatim (API):** id vc2-1c-1gb, monthly_cost 5, hourly_cost 0.007

---

### 4. Akamai / Linode

**Opened:** linode.com/pricing (redirects to akamai.com/cloud/pricing), akamai.com/cloud/pricing/cpu, akamai.com/cloud/pricing/block-storage

| Shape | Plan | vCPU / RAM / disk / transfer | Hourly | Monthly |
|---|---|---|---|---|
| A | Nanode 1 GB (shared) | 1 / 1 GB / 25 GB / 1 TB | $0.0075 | $5.00 |
| B, C | Linode 4 GB (shared) | 2 / 4 GB / 80 GB / 4 TB | $0.0360 | $24.00 |
| D, E | Linode 8 GB (shared) | 4 / 8 GB / 160 GB / 5 TB | $0.0720 | $48.00 |
| D (dedicated) | G8 Dedicated 8x2 | 2 / 8 GB / 80 GB / 0 TB | $0.11 | hourly only |
| C (dedicated) | G6 Dedicated 4 GB | 2 / 4 GB / 80 GB / 4 TB | $0.054 | $36.00 |
| E (dedicated) | G8 Dedicated 8x4 | 4 / 8 GB / 80 GB / 0 TB | $0.14 | hourly only |

- Linode 2 GB has only 1 vCPU ($12.00, $0.0180), so it does not meet shape B.

**Notes:**
- **Billing:** hourly, rounded up to the nearest hour.
- **Powered-off Linodes are billed:** "We maintain your saved data and reserve your ability to use other resources".
- **Egress:** "Egress overage costs = US$0.005 per GB". G8 plans "no longer include bundled egress".
- **Block storage:** "Volumes start at $0.10/GB per month ($0.00015/GB per hour)."
- **IPv4:** an extra IP is a separate billed service; no price shown.
- The page says some plan prices differ by region; the region the shown tables apply to is not stated.
- No spot product.

**Verbatim:** "| Linode 4 GB | $24.00 | $0.0360 | 4 GB | 2 | 80 GB | 4 TB | 40/4 Gbps |"

---

### 5. OVHcloud US (USD)

**Opened:** us.ovhcloud.com/vps/ and /public-cloud/prices/ failed with "too many redirects", as did every ovhcloud.com page I tried. Used OVHcloud's official order-catalog API instead:
- api.us.ovhcloud.com/1.0/order/catalog/formatted/vps?ovhSubsidiary=US (read in full)
- api.us.ovhcloud.com/1.0/order/catalog/formatted/cloud?ovhSubsidiary=US (partly read)

**VPS** (catalog monthly renew price, no commitment; datacenters US-EAST-VA and US-WEST-OR):

| Shape | Plan | vCPU / RAM / disk | Monthly |
|---|---|---|---|
| A | vps-starter-1-2-20 (legacy) | 1 / 2 GB / 20 GB | $4.20 |
| B | vps-le-2-2-40 ("Limited Edition") | 2 / 2 GB / 40 GB | $5.50 |
| A–E | VPS-1 2026 (vps-2025-model1) | 4 / 8 GB / 75 GB | $7.60 |
| — | VPS-2 2026 | 6 / 12 GB / 100 GB | $11.75 |
| C | vps-essential-2-4-40 | 2 / 4 GB / 40 GB | $12.50 |
| D | vps-essential-2-8-40 | 2 / 8 GB / 40 GB | $18.80 |

- The catalog lists legacy plans (Starter, Value, Essential, Comfort, Elite, LE). Whether they can still be ordered on the website is not verified.

**Public Cloud** (catalog; instance specs are not in the catalog, so the shape mapping is not verified):

| Flavor | Hourly | Monthly |
|---|---|---|
| d2-2 | $0.0129 | $7.08 |
| d2-4 | $0.0256 | $14.18 |
| d2-8 | $0.0461 | $25.53 |
| b3-8 | $0.0605 | not seen |
| b2-7 | $0.0879 | $31.19 |
| c3-4 | $0.054 | not seen |
| c3-8 | $0.1078 | not seen |

- volume.classic: 0.000066 per GB-hour.
- publicip: $0.00319 per hour.
- Floating IP: $2.33 per month.
- No spot product seen.

**Verbatim (catalog):** invoiceName "VPS-1 2026", description "VPS 4 vCPU 8 GB RAM 75 GB disk", price 7.6 (priceInUcents 760000000)

---

### 6. Scaleway (EUR, Paris fr-par-1)

**Opened:** scaleway.com/en/pricing/virtual-instances/ and the docs returned 403. Used the official public catalog api.scaleway.com/product-catalog/v2alpha1/public-catalog/products. It gives hourly prices only; no monthly prices. All plans below are "general_availability".

| Shape | Plan | vCPU / RAM / storage | Hourly |
|---|---|---|---|
| A | STARDUST1-S | 1 shared x86 / 1 GiB / local SSD | €0.0006 |
| A, B | DEV1-S | 2 shared x86 / 2 GiB / local SSD | €0.008976 |
| C | DEV1-M | 3 shared x86 / 4 GiB / local SSD | €0.020196 |
| C (Arm) | BASIC2-A2C-4G | 2 shared Arm / 4 GiB / block only | €0.023 |
| D (Arm) | BASIC2-A2C-8G | 2 shared Arm / 8 GiB / block only | €0.0345 |
| D, E (x86) | DEV1-L | 4 shared x86 / 8 GiB / local SSD | €0.04284 |
| E (Arm) | BASIC2-A4C-8G | 4 shared Arm / 8 GiB / block only | €0.0517 |
| D (dedicated) | STANDARD2-A2C-8G (Arm) | 2 / 8 GiB | €0.0586 |
| D (dedicated) | POP2-2C-8G (x86) | 2 / 8 GiB | €0.0735 |
| C (dedicated) | COMPUTE3-X2C-4G | 2 / 4 GiB | €0.0585 |

Other x86 shared plans: PLAY2-PICO (1/2) €0.01428, PLAY2-NANO (2/4) €0.02754, PLAY2-MICRO (4/8) €0.05508, BASIC3-X2C-4G €0.039449.

**Storage prices** (the catalog shows "per GB" and does not name the time unit):
- Block Low Latency 5K: 0.000129999
- Block Low Latency 15K: 0.000177
- Local SSD: 0.000049

**Verbatim:** "DEV1-S - fr-par-1 (0.008976€ per hour)"

---

### 7. Oracle Cloud (OCI)

**Opened:** oracle.com/cloud/price-list, /compute/pricing and /cloud/free returned 403. Used instead:
- apexapps.oracle.com/pls/apex/cetools/api/v1/products/?currencyCode=USD (Oracle price-list API)
- docs.oracle.com Always Free resources, preemptible instances, compute shapes, and resource billing for stopped instances

**Unit prices:**

| Shape family | OCPU-hour | GB-hour | Notes |
|---|---|---|---|
| A1 Flex (Ampere, Arm) | $0.01 | $0.0015 | Price list free range 0–3,000 OCPU-h and 0–18,000 GB-h |
| A2 Flex (AmpereOne, Arm) | $0.014 | $0.002 | |
| E5 Flex (AMD) | $0.03 | $0.002 | |
| E6 Flex (AMD) | $0.03 | $0.002 | |
| E4 (AMD) | $0.025 | $0.0015 | |

**OCPU to vCPU:**
- "1 OCPU on Arm A1 … = 1 vCPU"
- "1 OCPU on Arm A2 … = 2 vCPUs"
- "1 OCPU on x86 (AMD and Intel) = 2 vCPUs"

**Hourly cost per shape (computed from the unit prices):**

| Shape | A1 | A2 | E5/E6 |
|---|---|---|---|
| A | 1 OCPU + 1 GB: $0.0115 | 1 OCPU (2 vCPU) + 1 GB: $0.016 | 1 OCPU (2 vCPU) + 1 GB: $0.032 |
| B | 2 + 2 GB: $0.023 | 1 OCPU + 2 GB: $0.018 | 1 + 2 GB: $0.034 |
| C | 2 + 4 GB: $0.026 | 1 + 4 GB: $0.022 | 1 + 4 GB: $0.038 |
| D | 2 + 8 GB: $0.032 | 1 + 8 GB: $0.030 | 1 + 8 GB: $0.046 |
| E | 4 + 8 GB: $0.052 | 2 OCPU + 8 GB: $0.044 | 2 + 8 GB: $0.076 |

For shape E, disk is extra (see block volume below). Monthly prices are not shown.

**Notes:**
- **Block volume:** $0.0255 per GB-month, plus performance units at $0.0017 per VPU per GB-month.
- **Egress (North America/Europe/UK):** $0 for the first 10,240 GB a month, then $0.0085/GB.
- **Preemptible:** "Preemptible capacity costs 50% less than on-demand capacity in all regions." A1, E4, E5 and E6 are supported; A2 is not in the list.
- **Stopped standard shapes:** "Stopping an instance pauses billing."
- **Always Free:**
  - Up to two VM.Standard.E2.1.Micro instances, each with "1/8th of an OCPU", 1 GB memory and 50 Mbps internet bandwidth.
  - Ampere A1: "the first 1,500 OCPU hours and 9,000 GB hours per month … equivalent to 2 OCPUs and 12 GB of memory". This conflicts with the price-list API's free range of 3,000 OCPU-h / 18,000 GB-h.
  - 200 GB block volume total and 10 TB a month of outbound data.
  - Home region only. Idle instances (under 20% CPU, network and A1 memory use at the 95th percentile over 7 days) may be reclaimed.

**Verbatim:** "Preemptible capacity costs 50% less than on-demand capacity in all regions."

---

### 8. Google Compute Engine

**Opened:**
- cloud.google.com/compute/vm-instance-pricing and /vpc/network-pricing: the page text was empty (JavaScript-rendered).
- cloud.google.com/spot-vms/pricing: over 10 MB, not readable.
- /compute/disks-network-pricing: 404.
- Readable: docs.cloud.google.com/free/docs/free-cloud-features, docs.cloud.google.com/compute/docs/instances/committed-use-discounts-overview, docs.cloud.google.com/compute/docs/instances/spot.

**Machine prices: SECONDARY SOURCE.** These come from gcloud-compute.com, a third-party site maintained by Nils Knieling, "last updated Sun Nov 29 2026". It says "The accuracy of the data is not guaranteed." Prices are identical in us-central1 and us-east1.

| Shape | Machine | vCPU / RAM | Hourly | Monthly | Spot (hourly) | 1-yr CUD (monthly) | 3-yr CUD (monthly) |
|---|---|---|---|---|---|---|---|
| A | e2-micro | 2 shared / 1 GB | $0.0084 | $6.11 | $0.005 | $3.85 | $2.75 |
| B | e2-small | 2 shared / 2 GB | $0.0168 | $12.23 | $0.0101 | $7.70 | $5.50 |
| C | e2-medium | 2 shared / 4 GB | $0.0335 | $24.46 | $0.0201 | $15.41 | $11.01 |
| D | e2-standard-2 | 2 / 8 GB | $0.067 | $48.92 | $0.0402 | $30.82 | $22.01 |
| E | e2-standard-4 | 4 / 16 GB | $0.134 | $97.84 | $0.0804 | $61.64 | $44.03 |
| E | n4-highcpu-4 | 4 / 8 GB | $0.1531 | $111.75 | $0.0872 | $70.40 | $50.29 |
| E (Arm) | c4a-highcpu-4 | 4 / 8 GB | $0.1515 | $110.61 | $0.0904 | $72.97 | $49.79 |

- e2-highcpu-4 (4 vCPU / 4 GB, $0.0989) does not meet shape E. No disk is included in any of these.

**Official statements:**
- **Spot:** "up to 91% discounts". "Spot prices can change up to once every day."
- **Flexible CUD (E2 listed):** 28% for 1 year, 46% for 3 years. Resource-based CUD: "up to 55%".
- **Free tier:** "1 non-preemptible e2-micro VM instance per month" in us-west1, us-central1 or us-east1. Also "30 GB-months standard persistent disk" and "1 GB of outbound data transfer from North America" per month.

**Verbatim (official):** "Spot VMs are available at much lower prices---up to 91% discounts for many machine types"

---

### 9. Azure Linux VMs (East US, pay-as-you-go)

**Opened:**
- prices.azure.com Retail Prices API (several queries)
- learn.microsoft.com: Basv2, Bv1, Dasv6, disk types, states-billing

| Shape | VM | vCPU / RAM | Pay-as-you-go hourly | Spot hourly | Savings plan 1y / 3y (hourly) | Reserved 1y / 3y (whole term) |
|---|---|---|---|---|---|---|
| A | B1s (Bv1, Intel) | 1 / 1 GiB | $0.0104 | none listed | $0.0070044 / $0.00468624 | not returned |
| B, C | B2als v2 (AMD) | 2 / 4 GiB | $0.0376 | $0.03384 | $0.025192 / $0.01692 | $194 / $375 |
| C | B2s (Bv1) | 2 / 4 GiB | $0.0416 | none listed | $0.0280176 / $0.01874496 | not returned |
| D | B2as v2 | 2 / 8 GiB | $0.0752 | $0.06768 | $0.050384 / $0.03384 | $389 / $751 |
| D | B2ms (Bv1) | 2 / 8 GiB | $0.0832 | none listed | $0.0560352 / $0.03748992 | not returned |
| D | D2as v6 | 2 / 8 GiB | $0.0908 | $0.01915 | $0.062652 / $0.041768 | $469 / $907 |
| D | D2as v7 | not opened | $0.0908 | $0.016998 from 2026-12-01 | $0.062652 / $0.041768 | $469 / $907 |
| E | B4als v2 | 4 / 8 GiB | $0.133 | $0.1197 | $0.08911 / $0.05985 | $688 / $1,330 |
| E | D4as v6 | 4 / 16 GiB | $0.182 | $0.038384 | $0.12558 / $0.08372 | $939 / $1,814 |
| E | D4as v7 | not opened | $0.182 | $0.03407 from 2026-12-01 | $0.12558 / $0.08372 | $939 / $1,814 |

- B2ats v2 (2 vCPU / 1 GiB) costs $0.0094 but does not meet shape B.
- B4ms is $0.166. B1ms is $0.0207.
- Reserved prices are the API's figure for the whole term; its unit field reads "1 Hour".

**Notes:**
- B-series is burstable. Basv2 and Dasv6 are AMD x86 with no local disk.
- Bv1 is "in the End of Life lifecycle stage and have an announced retirement".
- No OS disk is included. Managed disk prices per month:

| Disk | Size | Monthly |
|---|---|---|
| Standard SSD E4 | 32 GiB | $2.40 |
| Standard SSD E6 | 64 GiB | $4.80 |
| Premium SSD P6 | 64 GiB | $10.207 |
| Standard HDD S6 | 64 GiB | $3.008 |

- **Public IP:** Standard IPv4 static $0.005/hour.
- **Egress (Routing Preference: Internet):** first 100 GB $0, then $0.08/GB, with lower tiers at higher volumes.
- **Billing state:** Stopped (allocated) is "Billed". Deallocated is "Not billed", but disks and networking still charge.

**Verbatim (API):** Standard_B2als_v2 | Virtual Machines Basv2 Series | B2als v2 | 0.0376 | 1 Hour

---

### 10. Amazon Lightsail (Linux/Unix with IPv4)

**Opened:** aws.amazon.com/lightsail/pricing/, aws.amazon.com/lightsail/faq/

| Shape | Bundle | vCPU / RAM / SSD / transfer | Monthly | IPv6-only monthly |
|---|---|---|---|---|
| A | $7 | 2 / 1 GB / 40 GB / 2 TB | $7 | $5 |
| B | $12 | 2 / 2 GB / 60 GB / 3 TB | $12 | $10 |
| C | $24 | 2 / 4 GB / 80 GB / 4 TB | $24 | $20 |
| D | $44 | 2 / 8 GB / 160 GB / 5 TB | $44 | $40 |
| E | $84 | 4 / 16 GB / 320 GB / 6 TB | $84 | n/s |

- Hourly prices are not shown on the page.
- Instances created on or before June 29, 2023 on the $7 and $12 bundles have 1 vCPU.

**Notes:**
- **Burstable:** "Lightsail uses burstable performance instances that provide a baseline level of CPU performance."
- **Billing:** "we charge you the fixed hourly price, up to the maximum monthly plan cost."
- **Stopped instances are billed:** "charged only when they're in the running or stopped state."
- **Overage:** only outbound transfer above the allowance is charged; the page's example rate is $0.09/GB.
- **Block storage:** $0.10/GB-month.
- **Public IP:** included. "Static IPs are not charged extra when attached to a Lightsail instance."
- No spot product.

**Verbatim:** "we charge you the fixed hourly price, up to the maximum monthly plan cost."

---

### Not verified

**GCP:**
- All machine prices above come only from the secondary source; the official pages could not be read.
- Persistent disk price per GB-month, standard egress per GB, external IPv4 price, e2-custom pricing and billing granularity.

**OVHcloud:**
- Whether the legacy VPS plans can still be ordered.
- Public Cloud flavor specs, so the shape mapping is unconfirmed.
- Monthly prices for b3-8, c3-4 and c3-8.
- VPS and Public Cloud egress and traffic policy, billing granularity, and powered-off billing.

**Scaleway:**
- Monthly prices or caps, IPv4 price, egress price, billing granularity, powered-off billing, savings plan, and the storage-price time unit.
- STARDUST1-S's €0.0006/h is as the catalog shows it, with no mention of storage or IP add-ons.

**Hetzner:**
- Volume price per GB.
- The hourly price for CCX13 at US sites.
- The exact traffic-overage unit (the page's wording is "per hour").

**Vultr:** block storage price per GB, IPv4 policy, and its pricing-page wording (the page returned 403).

**Akamai/Linode:** additional IPv4 price, the monthly-cap rule, and which region the shown table applies to.

**DigitalOcean:** Premium Intel/AMD rows and reserved IP price.

**Oracle:** billing granularity and minimum, public IP charges, and whether boot volumes bill while an instance is stopped.

**Azure:**
- Reservation prices for Bv1 sizes (the API returned none).
- Dasv7 size specs.
- Spot for Bv1 (none returned).

**Lightsail:** hourly prices and billing granularity.

## N10. What AWS counts as a vCPU

*A check of AWS's CPU options table. Returned 1 December 2026.*

**Pages read**
- https://aws.amazon.com/ec2/instance-types/ (HTTP 200). This is a marketing page: category blurbs and links to instance pages. It does not define a vCPU and does not mention threads, hyperthreading or physical cores for any family. It did not answer, so I went on to the second URL.
- https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/cpu-options-supported-instances-values.html (HTTP 200). This page is tables only. I read the first ~40k of 131k characters word for word. The rest came back only as a model-made summary, which says no sentence on the page defines a vCPU.

**1. x86 in general (C6a, M6a, C5, M5): is a vCPU a hyperthread?**
The page does not say so in words. The tables show 2 threads per core by default, so 2 vCPUs per core, which fits vCPU = thread. Rows as given:
- "m5.large | 2 | 1 | 2 | 1 | 1, 2"
- "m6a.large | 2 | 1 | 2 | 1 | 1, 2"
- "c5.large | 2 | 1 | 2 | 1 | 1, 2"
- "c6a.large | 2 | 1 | 2 | 1 | 1, 2"

The Intel families (m6i, m7i, m8i) show the same 2 threads per core.

**2. Graviton (C6g, M6g, T4g): is a vCPU a full physical core?**
The page does not say so in words. The tables show 1 thread per core and vCPUs equal to cores, which fits vCPU = physical core:
- "c6g.large | 2 | 2 | 1 | 1, 2 | 1"
- "m6g.large | 2 | 2 | 1 | 1, 2 | 1"
- "t4g.nano | 2 | 2 | 1 | 1, 2 | 1"

The other Graviton families (m7g, m8g, m9g, t9g) follow the same pattern.

**3. C7a and M7a: is a vCPU a physical core?**
The page does not say so in words. The tables show 1 thread per core and vCPUs equal to cores, which fits vCPU = physical core:
- M7a, from the part I read word for word: "m7a.large | 2 | 2 | 1 | 1, 2 | 1". The other M7a sizes up to "m7a.48xlarge | 192 | 192 | 1" match.
- C7a rests only on the model-made summary of the unread part, not text I saw. It reports c7a.large as 2 vCPUs, 2 cores, 1 thread per core. Treat this as less certain than the M7a rows.
- The newer AMD families m8a and m8azn also show 1 thread per core.

**4. T3 and T3a: thread or core?**
The page does not say so in words. The tables show 2 threads per core, which fits vCPU = thread:
- "t3.nano | 2 | 1 | 2 | 1 | 1, 2"
- "t3a.nano | 2 | 1 | 2 | 1 | 1, 2"

All T3 and T3a sizes match, for example "t3.2xlarge | 8 | 4 | 2".

The summary of the unread part wrongly says the page "does not mention T3/T3a". The T3 and T3a rows are in the part I read word for word, so don't trust the summary on that point.

**A page that may have the actual sentence (not fetched)**
The instance-types page links to https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/instance-types.html. It is on a different host from that page, so I didn't fetch it, and I can't tell you what it says. If you need an actual sentence from AWS rather than the table numbers, that page is the one to fetch next.

## N11. API stability of usage-billed platforms

*API, change history, SLA and company record of the usage-billed platforms. Returned 1 December 2026.*

I opened every source below with WebFetch today. Quotes are short and verbatim. Search snippets are not used as evidence. Status-page counts cover what each page showed today.

### A. AWS (EC2, Spot, Fargate/ECS)
1. **Interface:**
   - EC2 has a documented Query API plus the AWS SDKs and CLI.
   - The version has not changed since 2016: "For the Amazon EC2 API, the version is 2016-11-15." (https://docs.aws.amazon.com/ec2/latest/devguide/Query-Requests.html)
   - Format changes are announced with dates instead of a new version. Example: "As of July 31 2025, the XML data structures in the responses will no longer include new lines and indentations."
   - The ECS API reference was "last published on November 30, 2026" but shows no version date (https://docs.aws.amazon.com/AmazonECS/latest/APIReference/Welcome.html).
   - A written backward-compatibility statement for EC2 is NOT VERIFIED: the AWS SDK reference page would not render.
2. **Spot interruption:** "a warning that is issued two minutes before Amazon EC2 stops or terminates your Spot Instance". The page also says notices "are emitted on a best effort basis". With hibernation as the behaviour there is no two-minute warning. (https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/spot-instance-termination-notices.html)
3. **SLA:**
   - EC2: "Monthly Uptime Percentage of at least 99.99%" per region and "at least 99.5%" per single instance. "Last Updated: May 25, 2022". (https://aws.amazon.com/compute/sla/)
   - ECS/Fargate: 99.99% for services spread across two or more AZs, 99.5% per task. "Last Updated: May 25, 2022". (https://aws.amazon.com/ecs/sla/)
4. Items 5 to 7 were skipped, as you asked.

### B. Fly.io Machines
1. **Interface:**
   - REST: "The Fly Machines REST API provides resources to provision and manage Fly Apps, Fly Machines, and Fly Volumes." (https://docs.fly.io/machines/api)
   - Paths are `/v1/...`, for example `POST /v1/apps/{app}/machines/{id}/suspend`. An OpenAPI spec is at https://docs.fly.io/api/machines/openapi.json.
   - Public base URL is `https://api.machines.dev`. Rate limit: "1 request, per second, per action" with bursts to 3. (https://docs.fly.io/machines/api/working-with-machines-api)
   - No versioning or deprecation policy appears on these pages.
   - **Suspend/resume:**
     - "The next start operation will attempt (but is not guaranteed) to resume the Machine from the snapshot." (https://docs.fly.io/machines/api/machines-resource)
     - Limits: "≤ 2 GB memory" and "Snapshots aren't guaranteed to persist". Resume takes "a few hundred ms". (https://docs.fly.io/reference/suspend-resume)
   - **GPU Machines retired:** The blog banner reads "Fly GPUs are deprecated and will be unavailable after August 1." (https://fly.io/blog/what-are-these-gpus-really/)
     - Fly staff on May 4, 2026: "affected customers were contacted directly" (https://community.fly.io/t/looking-to-purchase-gpu/27785).
     - A community thread title says July 31, 2026, from a customer email; it was not posted by staff.
2. **Status:** Machines carry no beta label. Launch date NOT VERIFIED.
3. **Tooling:**
   - Go client `fly-go`, described as "the library flyctl is built on". flyctl is a public GitHub repo. No other official SDKs; the docs suggest generating a client from OpenAPI.
   - The Terraform provider repo was "archived by the owner on Mar 1, 2024" and says it "is not currently maintained" (https://github.com/fly-apps/terraform-provider-fly).
   - Running in your own cloud: none found.
4. **SLA:** Enterprise only: "99.9%... in each calendar month", "as measured by Fly.io" (https://fly.io/legal/sla-uptime/). Plans are Standard $29, Premium $199, Enterprise "$2,500+ /mo", and only Enterprise lists "99.9% uptime SLA" (https://fly.io/support).
5. **Reliability:** The status history (https://status.flyio.net/history) lists 23 entries in October, 16 in November and 1 on Dec 1, including maintenance. It shows no severity labels and no uptime percentages beyond "100% uptime" labels.
   - Examples: "Elevated issues with the Machines API" (Oct 30), "LAX region outage" (Nov 14), registry push errors for about 9 h (Nov 11), "Capacity constraints in ORD" for about 5h20m (Nov 25).
6. **Limits:**
   - No published default. A staff reply on Nov 12, 2025 says "The Machines limit is a fail-safe to prevent runaway creation of machines" and "please email us at billing@fly.io" to raise it.
   - In the same thread the cap was described as 50 machines per organisation (https://community.fly.io/t/is-the-maximum-of-50-machines-correct/26432).
7. **Company:**
   - $25M Series D on July 24, 2026, co-led by Dell Technologies Capital and Intel Capital. "Scott Johnston has joined as CEO" (https://www.intelcapital.com/fly-io-doubles-down-on-computers-for-agents-with-25m-to-deliver-the-next-generation-of-ai-infrastructure/).
   - Strategy shift, from the outgoing CEO's undated post: "Computers for Agents are, going forward, the focus of our company", and "Fly Machines and our Platform As A Service features aren't going anywhere." (https://fly.io/blog/kurt-scott-money-sprites/)
   - The VP of Engineering on Aug 3, 2026: "There is no timeline and no internal doc with a sunset date in it." (https://community.fly.io/t/so-how-long-have-we-got-until-the-apps-and-machine-platform-starts-winding-down/28380)
   - Founding year NOT VERIFIED; Intel Capital says "nearly a decade".

### C. Koyeb
1. **Interface:**
   - The official API reference page did not render for WebFetch.
   - The official Go client README says "API version: 1.0.0", "All URIs are relative to https://app.koyeb.com", and lists `Post /v1/services/{id}/pause` and `/resume` (https://github.com/koyeb/koyeb-api-client-go/blob/main/api/v1/koyeb/README.md).
   - No written versioning or deprecation policy found.
   - **Changelog** (https://www.koyeb.com/changelog): no breaking changes listed. The Jan 23, 2026 entry added PATCH partial updates. The last entry is Feb 27, 2026; nothing has been posted since the acquisition.
2. **Scale-to-zero:** "Scale-to-Zero is currently in public preview." "The Light Sleep feature is currently in public preview." Deep Sleep is the default, with a 1 to 5 s cold start; Light Sleep starts in about 200 ms. (https://www.koyeb.com/docs/run-and-scale/scale-to-zero)
3. **Tooling:**
   - Terraform `koyeb/koyeb`, version 0.1.2 in their docs (https://www.koyeb.com/docs/iac/terraform).
   - Sandbox SDKs in Python and JavaScript (https://www.koyeb.com/docs/sandboxes), plus CLI and Pulumi.
   - BYOC and dedicated racks are listed as custom options (https://www.koyeb.com/pricing).
   - Platform open-source status: no evidence found.
4. **SLA:**
   - The pricing page lists Scale "99.9% uptime SLA" and Enterprise "99.99% uptime SLA"; Pro has none.
   - The legal SLA, dated "June, 28th 2024", only says the rate "varies depending on the chosen Subscription" (https://www.koyeb.com/docs/legal/sla).
5. **Reliability** (https://status.koyeb.com/history/1):
   - 4 incidents from October to December:
     - Oct 16: "500 errors in the API and control panel", 24 min, major
     - Nov 11: two partial outages, 1h19m and 4h42m
     - Nov 13: partial outage, 27 min
   - API uptime 99.94% in October and 99.86% in November.
   - September was not shown.
6. **Limits:** Pro has 100 CPU concurrency and 20 GPU; Scale has 1000 and 40; Enterprise is custom ("Contact us").
7. **Company:**
   - "Founded in 2020", raised "$8.6 million", 13 employees plus 3 founders. On Feb 17, 2026 Mistral AI agreed to buy it; terms were not disclosed (https://techcrunch.com/2026/02/17/mistral-ai-buys-koyeb-in-first-acquisition-to-back-its-cloud-ambitions).
   - Koyeb's own post (https://www.koyeb.com/blog/koyeb-is-joining-mistral-ai-to-build-the-future-of-ai-infrastructure):
     - "The Starter plan will soon be removed"
     - "Koyeb will continue to operate without disruption"
     - "subject to closing conditions"
     - Koyeb is to become part of Mistral Compute.

### D. Northflank
1. **Interface:**
   - REST: "The API is available at https://api.northflank.com/v1/", default "1000 requests per hour" (https://northflank.com/docs/v1/api/use-the-api).
   - No versioning policy. Many endpoints are marked: "This endpoint is deprecated and will be removed in the future... Requests should instead use the relevant PATCH endpoint." No date or notice period is given (https://northflank.com/docs/v1/api/project/services/scale-service).
   - The changelog lists no breaking changes; the latest entry is Sep 24, 2026 (https://northflank.com/changelog).
2. **Status:** No beta label on the core platform. GA date NOT VERIFIED.
3. **Tooling:**
   - `@northflank/js-client`, a Python client and a CLI (https://northflank.com/docs/v1/api/use-the-javascript-client).
   - Terraform provider NOT VERIFIED.
   - BYOC: "provisions and manages Kubernetes clusters within your cloud environment" on AWS, GCP, Azure, OCI and CoreWeave (https://northflank.com/features/bring-your-own-cloud).
   - Not open source as far as found.
4. **SLA:** Enterprise only: "The Enterprise plan includes a 99.99% uptime SLA" (https://northflank.com/docs/v1/application/enterprise). Sandbox and Pay-as-you-go plans list no SLA (https://northflank.com/pricing).
5. **Reliability** (https://status.northflank.com/history/1):
   - Oct 20, 2026: "Partial Control Plane Degredation", 6h50m.
   - Oct 30, 2026: "Security incident", listed as a major outage lasting 435h44m.
   - The incident report (https://northflank.com/blog/incident-report-october-30-security-incident), "Published 17th November 2026", says an attacker "exploited a previously unknown vulnerability in Northflank's API" and achieved remote code execution. Secrets were taken from 1.5% of teams. All API tokens were revoked, and customers were told to rotate every secret.
   - App uptime was 99.50% in October; the API shows 100%.
6. **Limits:** Sandbox (free) plan is capped at $20 a month of resources and one BYOC cluster of up to 12 vCPU. Pay-as-you-go compute is "Unlimited". Enterprise means "Talk to our team".
7. **Company:** "Since our founding in early 2019". On Nov 11, 2024 it announced "$22 million in Series A and Seed funding" led by Bain Capital Ventures and Vertex Ventures US (https://northflank.com/blog/northflank-raises-22m-to-make-kubernetes-work-for-your-developers-ship-workloads-not-infrastructure). Headcount not stated.

### E. Beam Cloud
1. **Interface:**
   - Workspace REST API at "https://app.beam.cloud/api/v1". Its route table covers apps, deployments (start/stop), tasks, containers and databases. It has **no VM create/stop/start/delete routes**; VM commands appear only as CLI (https://docs.beam.cloud/v2/reference/platform-api.md).
   - VM lifecycle is in the SDKs: Python `beam-client` (`VM(...).create()`, `.stop()`, `.start()`, `.pause()`, `.resume()`, `.remove()`) and JS `@beamcloud/beam-js` (https://docs.beam.cloud/v2/vm/sdk.md).
   - Versions: `beam-client` 0.2.243, uploaded 2026-11-28, still 0.x (https://pypi.org/pypi/beam-client/0.2.243/json). npm `@beamcloud/beam-js` 1.1.6, repository now `beam-client` repo `/js`. The old `beam-cloud/beam-js` repo is archived, last push 2026-10-12 (https://api.github.com/repos/beam-cloud/beam-js).
   - v1 to v2: "Beam V1 was deprecated on September 16, 2024, and all V1 data and deployments have been deleted." No notice period is stated (https://docs.beam.cloud/v2/releases/v2-upgrade).
   - No written deprecation policy, and no changelog: beam.cloud/changelog returns 404.
2. **Open-source runtime (beta9):**
   - Today https://github.com/beam-cloud/beta9 and https://api.github.com/repos/beam-cloud/beta9 both return **404**. The org repo listing does not include it, and the docs self-hosting page (https://docs.beam.cloud/v2/self-hosting/overview) also returns 404.
   - pkg.go.dev still shows a pseudo-version "Published: Nov 24, 2026", licence "AGPL-3.0", and advisory "GO-2026-4390: Beam Exposes sensitive information via joinCleanPath function" (https://pkg.go.dev/github.com/beam-cloud/beta9).
   - Whether it was deleted, made private or renamed is NOT VERIFIED.
3. **VMs and runners:**
   - Site banner: "Persistent VMs are now available." No beta or new label (https://www.beam.cloud/virtual-machines).
   - Launch date NOT VERIFIED. The earliest dated trace is the `beam-vm-recipes` repo, created 2026-10-15.
   - The GitHub Actions runner docs carry no label or date (https://docs.beam.cloud/v2/vm/github-runners.md).
   - BYOC is offered for a management fee (https://www.beam.cloud/pricing).
4. **SLA:** None found. The pricing page has no SLA, and beam.cloud/terms returns 404.
5. **Reliability:** status.beam.cloud shows "All Systems Operational". Its RSS feed's newest incident is **June 17, 2025**, so there are no posted incidents for 17 months (https://status.beam.cloud/history.rss).
6. **Limits** (https://www.beam.cloud/pricing):
   - Developer: 30 concurrent vCPUs and 5 GPUs.
   - Team: 1,000 vCPUs and 50 GPUs.
   - Growth: custom ("Contact Us").
   - Paused or stopped VMs don't count toward the limit.
7. **Company:** Founded "2021", YC "Winter 2022", "Team Size: 5" (https://www.ycombinator.com/companies/beam). Investor logos include YC, Tiger Global and Charge Ventures; amounts not stated (https://www.beam.cloud/about).

**Signs of pricing or page instability:**
- Most GPU prices are "from"; some say "last" (RTX 5090 "last $0.77/GPU/hr", while the serverless RTX 5090 is "$1.09/hr").
- The headline VM rate is "$0.06/hr", but the default VM is "4 CPUs, 8 GiB" and "New accounts default to Performance", where 4 vCPU/8 GiB is "$0.28/hr".
- Storage is "Not billed yet", with planned pricing given.
- The pricing docs say "A workload keeps its tier's prices from its first run, even if rates change later".
- The VM docs say "One GPU per VM", while the pricing and VM product pages list VMs with no GPU option.

### F. Modal
1. **Interface:**
   - SDKs only. The sandbox docs use Python, JavaScript and Go and mention no REST API (https://modal.com/docs/guide/sandboxes).
   - "Only the official SDKs are currently considered to be stable... Any other public interfaces are undocumented, subject to change without warning" (https://frontend.modal.com/docs/guide/feature-maturity).
   - Python 1.0 was released "in May 2025" (https://modal.com/docs/guide/modal-1-0-migration). The latest is 1.7.0 (2026-12-01).
   - Policy: breaking changes ship "in `1.Y.0` releases"; pin `modal~=1.0.0`. The 1.0 notes say support windows "will lengthen" but give no duration.
   - Breaking 1.Y releases in the last 12 months (https://modal.com/docs/sdk/py/changelog):
     - 1.3.0 (2025-12-19)
     - 1.4.0 (2026-03-25)
     - 1.5.0 (2026-06-09)
     - 1.6.0 (2026-09-28): removed legacy Sandbox filesystem APIs
     - 1.7.0 (2026-12-01): requires Python 3.11 or later, removed NetworkFileSystem
   - The JS SDK is at 0.12.0, beta since 0.5.0, with breaking changes in 0.6, 0.7, 0.8, 0.9 and 0.12 (https://modal.com/docs/sdk/js/releases).
2. **Status:** Sandboxes carry no maturity label.
3. **Tooling:** `modal-client` is Apache-2.0 (https://api.github.com/repos/modal-labs/modal-client). The platform is not open source as far as found. Terraform and self-hosting were not found.
4. **SLA:** None on the pricing page (https://modal.com/pricing).
5. **Reliability:** 13 entries since Sep 1 on https://status.modal.com/, all short:
   - longest: storage degraded 2h08m (Sep 4)
   - Dashboard and sandbox down 14 min (Sep 16)
   - Sandboxes uptime figures of 99.989% to 100%
6. **Limits:** Starter "250 containers + 10 GPU concurrency". Team "10,000 containers + 50 GPU". Enterprise custom.
7. **Company:** $355M on May 21, 2026 at a $4.65B valuation, led by Redpoint and General Catalyst, about $300M annual revenue (secondary source: https://siliconangle.com/2026/05/21/serverless-ai-infrastructure-startup-modal-labs-seals-355m-funding-round/). Founding year NOT VERIFIED.

### G. Google Cloud Run
- **API:** REST v2 ("This is the preferred endpoint for all methods") and v1. No deprecation statement for v1 (https://docs.cloud.google.com/run/docs/reference/rest).
- **SLA:** Cloud Run service, non-GPU, **99.95%** (99.9% in Stockholm); GPU without zonal redundancy 99.5%. The page shows a modified date of Oct 14, 2026 (https://cloud.google.com/run/sla?hl=zh-CN).

### H. E2B and Daytona
**E2B:**
- REST "E2B Platform API" at `https://api.e2b.app`, OpenAPI "0.1.0", plus JS and Python SDKs at 2.67.0 (https://docs.e2b.dev/api-reference/sandboxes/pause-sandbox).
- Policy is informal: deprecated options "keep working until the next major version" (https://docs.e2b.dev/changelog).
- Many breaking changes in 2026:
  - access tokens and V1 builds disabled Aug 1, 2026, about 40 days after the June 22 announcement (https://docs.e2b.dev/migration/access-token-deprecation)
  - `POST /sandboxes` secure-only from Oct 12
  - Node 22.19+ and Python 3.11+ required from Oct 19
  - the Hobby limit cut from 20 to 10 concurrent sandboxes on Nov 16
- Open source: `e2b-dev/infra` is Apache-2.0 and active (https://api.github.com/repos/e2b-dev/infra). BYOC on AWS, GCP or Azure on the Enterprise plan.
- SLA: "Uptime and support terms are set in the Enterprise agreement" (https://e2b.dev/enterprise).
- Status page shows no incidents since Sep 1, region uptime 99.79% to 100% (https://status.e2b.dev/).

**Daytona:**
- REST at `https://api.daytona.com` (https://www.daytona.com/docs/api.md) plus TypeScript, Python, Ruby, Go and Java SDKs.
- A platform "v2" ships alongside v0 through SDK namespaces (https://www.daytona.io/docs/en/). No written deprecation policy.
- The changelog shows a breaking change in v0.215.0 (Sep 22, 2026) and the Android sandbox class removed in v0.222.0 (https://www.daytona.io/changelog).
- **Went closed source:** "Today we are moving Daytona's production codebase to closed source" (Jun 11, 2026, https://daytona.io/dotfiles/updates/daytona-is-going-closed-source). The repo is archived (https://api.github.com/repos/daytonaio/daytona) and says "This repository will receive no further updates, fixes, or releases".
- SLA: "99.95%"; credits only for "Tier 4 and above customers"; "Last updated: Aug 22, 2025" (https://www.daytona.io/sla).
- Status: 12 entries since Sep 1, including a Nov 13 outage and a security notice. On 28 November 2026 "an unauthorized party gained access to three of the hosts", exposing sandbox environment variables for about 600 organisations (https://status.app.daytona.io/incident/1140889).

### Summary table

| Provider | Interface and version | Written deprecation policy | Breaking changes or retirements in the last 12 months | Product GA since | SLA | Founded and ownership |
|---|---|---|---|---|---|---|
| AWS EC2/Fargate | Query API 2016-11-15, SDKs, CLI | Not verified (dated format notices only) | XML formatting change (Jul 31, 2025, just outside the window) | Not verified | EC2 99.99% region / 99.5% instance; ECS/Fargate 99.99% / 99.5% | Amazon (public) |
| Fly.io Machines | REST `/v1`, OpenAPI; Go client | No | GPU Machines unavailable after Aug 1, 2026; Terraform provider archived 2024 | Not verified (no beta label) | 99.9%, Enterprise only ($2,500+/mo) | Series D $25M Jul 2026; new CEO; focus shifted to Sprites |
| Koyeb | REST `/v1` (client says "API version 1.0.0") | No | Starter plan being removed; acquisition | Not verified; scale-to-zero and Light Sleep are public preview | Scale 99.9%, Enterprise 99.99% | Founded 2020; Mistral AI agreement Feb 17, 2026 |
| Northflank | REST `/v1`; JS and Python clients | Partial: endpoints marked "will be removed in the future", no notice period | None listed; Oct 30, 2026 security incident | Not verified | 99.99%, Enterprise only | Founded 2019; venture-backed ($22M, 2024) |
| Beam | REST `/api/v1` (no VM routes); SDK `beam-client` 0.2.x, JS 1.1.x | No | JS repo archived and moved; beta9 repo now 404; v1 deleted Sep 2024 | VMs "now available", date not verified | None found | Founded 2021, YC W22, team size 5 |
| Modal | SDKs only (Python 1.7.0, JS 0.12, Go) | Yes: breaking only in 1.Y.0; no stated window | 1.3, 1.4, 1.5, 1.6 and 1.7 each breaking; NFS removed | Not verified | None published | Private; $4.65B valuation May 2026 |
| Cloud Run | REST v2 (preferred) and v1 | Not checked | None found | Not checked | 99.95% | Google (public) |
| E2B | REST (OpenAPI 0.1.0) plus SDK 2.x | Informal ("until the next major version") | Many: access tokens killed with about 40 days' notice, secure-only, runtime minimums, Hobby concurrency cut | Not verified | Enterprise contract only | Not checked |
| Daytona | REST plus 5 SDKs; v0 and v2 side by side | No | Breaking v0.215; went closed source Jun 2026 | Not verified | 99.95%; credits Tier 4 and above | Not checked |

### Not verified
- **AWS:** a written EC2 backward-compatibility statement (the SDK reference page did not render); the ECS API version date.
- **Fly.io:** Machines launch or GA date; founding year; a documented default machine quota (only a 2025 staff forum reply); whether the GPU cutoff was July 31 or August 1, 2026 (the banner gives no year).
- **Koyeb:** official API reference content (page did not render); GA dates; whether the acquisition has closed; Starter removal date; platform open-source status.
- **Northflank:** Terraform provider; platform GA date; headcount.
- **Beam:** VM and CI-runner launch dates; why beta9 now returns 404; funding amounts; a VM REST API.
- **Modal:** founding year; any SLA in Enterprise contracts; Terraform or self-hosting.
- **Daytona and E2B:** company founding and funding; Daytona v2 maturity label (a snippet said "alpha", but I did not open that page) and the v0 sunset date.
- **Cloud Run:** a GA date.

## N12. API stability of VM clouds

*API, change history, SLA and availability of the VM clouds. Returned 1 December 2026.*

The two direct answers first:
- **Hetzner CX33 cannot be ordered today.** The CX and CAX plans are "not available" because of a capacity restriction that started 26 June 2026. No end date is published.
- **OVHcloud's "VPS-1 2026" is out of stock in both US datacenters.** It has been replaced by a "2027" range, in which the 4 vCPU / 8 GB size is now called VPS-2 2027, and its Linux build is also out of stock.

How the evidence was gathered: the research was split across seven parallel agents, one per provider, and I re-checked the key claims myself. Rule breaks you should know about:
- **Pages not opened with WebFetch.** OVHcloud's web pages loop on a redirect, and scaleway.com returns 403 to WebFetch. Those agents read the same public URLs with curl instead. They are marked [curl] below.
- **Pages that could not be read at all.** vultr.com, status.vultr.com and www.oracle.com return 403 (I confirmed the Vultr SLA 403 myself). Their SLAs are NOT VERIFIED.
- **What I re-checked myself with WebFetch:** the Hetzner cost-optimized page, the Hetzner status incident, the OVH stock route for VPS-1 2026, and DigitalOcean's billing page. All matched the agents' reports.

---

### A. Hetzner Cloud: CX33 (4 vCPU, 8 GB, 80 GB, €8.99/mo)

1. **API**
   - "Hetzner Cloud API", versioned only by the URL path: `"url": "https://api.hetzner.cloud/v1"` (https://docs.hetzner.cloud/cloud.spec.json).
   - Year v1 was released: NOT VERIFIED. The only evidence is that the hcloud-go client v1.0.0 is dated 2018-01-16.
   - Policy: "You can find all announced deprecations in our [Changelog]". No minimum notice period is written. Removed endpoints return `410 deprecated_api_endpoint`.
   - Breaking changes in the last 12 months (https://docs.hetzner.cloud/changelog). Notice periods ranged from about 1 to 12 months:
     - the `datacenter` property on Servers and Primary IPs was removed 2026-07-01
     - EC2-compatible metadata routes were removed 2026-08-01
     - "Data Center endpoints return HTTP 410 Gone" from 2026-10-01
     - the `deprecated` field on Image, Server Type and LB Type was removed 2026-11-02
     - deleting assigned IPs is blocked from 2026-05-01
     - the TTL becomes mandatory 2026-09-30
     - old cx22–cx52 / cpx11–51 types stopped being orderable 2026-01-01
     - announced: the HTTP Link header is removed 2027-04-01, and the network subnet type `server` on 2027-04-15
2. **Tooling**
   - Terraform: `hetznercloud/hcloud`, tier "partner", v1.70.2 (2026-10-26), in the github.com/hetznercloud org.
   - SDKs: Go (hcloud-go) and Python ("Official Hetzner Cloud python library"), plus the `hcloud` CLI. No other official languages were found.
3. **SLA**
   - "monthly availability of 99.9% for every Cloud Server" (https://docs.hetzner.com/general/company-and-policy/slas-cloud/).
   - Credit is paid as Cloud Credit, capped at "one hundred percent (100%)" of the monthly invoice. It must be claimed "within fourteen (14) calendar days" (https://www.hetzner.com/legal/cloud-server/).
4. **Reliability**
   - https://status.hetzner.com/ publishes no uptime percentage and no history archive. Incidents found individually, so the list may be incomplete:
     - Cloud API and Console "incorrect limit calculations": 2026-10-06, 08:20–10:03
     - Cloud API partly unavailable "Due to an ongoing attack": 2026-10-14, 12:58–14:25
     - IPv6 routing: 2026-10-13 11:00 to 10-14 08:36
     - new accounts unable to create servers: 2026-09-22 13:30 to 09-23 09:20
5. **Availability**
   - **Not orderable.** All eight CX and CAX plans show "not available" and "This product is currently unavailable. Please check back later." (https://www.hetzner.com/cloud/cost-optimized, verified myself).
   - **Why:** the page says "the number of available servers is limited". The status incident "Limited availability of cloud instances" ran from 2026-06-26 06:00 and is marked Resolved 2026-11-27. Its text says: "Due to the continuing high demand and the limited availability of required hardware components… we are currently required to restrict the creation of new cloud servers for both new customers and some of our existing customers. The selection… is made at random" (https://status.hetzner.com/incident/0a75c7ae-3377-41dc-aabe-601063724d24, verified myself).
   - **How long:** no end date is given. A secondary source (bitdoze.com, third party) saw all eight plans unorderable on 2 Sep, 8 Sep, 13 Oct and 20 Oct 2026.
   - **CPX:** every CPX block carries the same "currently unavailable" sentence, but there is no "not available" label (https://www.hetzner.com/cloud/regular-performance). The overview flags only Cost-Optimized, so a real CPX block is NOT VERIFIED.
   - **API:** the spec defines `412 resource_unavailable` ("not available for order") and `server_types.locations[].available`. A test creation was not run, so whether the API also blocks CX33 is NOT VERIFIED. The FAQ says a location may be "temporarily deactivated for some customers". The fraud FAQ says: "Products that are currently unavailable will remain unavailable even after you top up your account."
   - **Regions:** CX and CAX run only in FSN1, NBG1 and HEL1.
   - **US plans (Ashburn and Hillsboro: CPX and CCX only; same prices in both, EUR excl. VAT):** CPX11 €17.99, CPX21 €32.49, CPX31 (4 vCPU / 8 GB / 160 GB) €62.99, CPX41 €120.99, CPX51 €238.49. CCX13 starts at €43.99.
   - **New-customer checks:** the fraud FAQ says "we may ask you to verify your account" (ID or prepayment). There is a default resource limit with no number given; an increase is "only possible if you have been with us for a month and paid your first invoice."
6. **Automation and billing**
   - The API has create (POST /servers), poweroff, shutdown, create_image (snapshot) and DELETE.
   - Powered-off servers are billed: "We will bill you for your servers until you delete them, independent of their state." Billing is hourly, rounded up, and "will never exceed its monthly price cap" (https://docs.hetzner.com/cloud/billing/faq/).
   - Snapshots cost €0.0143 per GB per month, on the compressed size.
7. **Company**
   - Founded 1997. Hetzner Online GmbH is private: "not dependent on investors".
   - 2026 price changes:
     - price statement of 23 Feb, effective 1 Apr
     - "All dedicated servers and cloud plans" adjusted for new orders from 15 Jun 2026
     - Helsinki CPX and CCX cut 15% on 10 Nov (https://www.hetzner.com/pressroom/)
   - No acquisition.

### B. OVHcloud US

1. **API**
   - v1 `"apiVersion":"1.0"` (https://api.us.ovhcloud.com/1.0/vps.json). v2 exists at /v2 but does not cover VPS.
   - Year released: NOT VERIFIED. The earliest v2 evidence is a 2023 guide.
   - Policy (https://raw.githubusercontent.com/ovh/docs/develop/pages/manage_and_operate/api/apiv2/guide.en-us.md): breaking changes bump the major version, and the previous one "will remain active for a specified period of time". No length is given.
   - Each route carries a deprecatedDate and a deletionDate. Observed notice was about 3 to 6 months.
   - Changes in the last 12 months:
     - VPS `/veeam/*` routes: deprecated 2026-07-15, deletion 2026-10-15
     - `DELETE /vps/{sn}/option/{option}`: deletion 2026-12-25
     - `/order/catalog/formatted/vps`, the catalog you cited, is "DEPRECATED" with deletion 2025-02-01. It still answers but omits the 2027 range.
     - Terraform v2.24.0 deprecates `ovh_cloud_project_instance`
2. **Tooling**
   - Terraform: `ovh/ovh`, tier "partner", v2.26.0 (2026-11-25), with an `ovh_vps` resource.
   - SDKs: Python, Go, Node and PHP (github.com/ovh), each with an `ovh-us` endpoint.
3. **SLA [curl]**
   - VPS: "VPS 1-6 99.9%". Credits: 10% below 99.9%, 30% below 99.0%, 100% below 95.0% (https://us.ovhcloud.com/legal/sla/vps/).
   - Public Cloud: "Public Cloud Instance … 99.99%" and "Discovery Instance 99.95%" (d2). Credit is 10%, or 100% below 95% (https://us.ovhcloud.com/legal/sla/public-cloud/).
4. **Reliability**
   - https://status.us.ovhcloud.com/ publishes no uptime percentage. Counts for 2 Sep to 1 Dec come from page summaries and may be slightly off.
   - VPS: about 25 host incidents, 23 at US-EAST-VA. The longest ran Nov 4–8 (about 97 h).
   - Public Cloud: about 25 host incidents, 22 in US-EAST-VA-1. "Issue affecting PCI service in US-EAST-VA-1" ran Oct 30 to Nov 3 (about 93 h).
   - Open today: VPS "Partial Service Disruption" (extra-IPv4 ordering).
5. **Availability**
   - The catalog entry is real (4 vCPU / 8 GB / 75 GB, $7.60), but **VPS-1 2026 is out of stock** at US-EAST-VA and US-WEST-OR for both Linux and Windows (https://api.us.ovhcloud.com/1.0/vps/order/rule/datacenter?ovhSubsidiary=US&planCode=vps-2025-model1, verified myself).
   - The US site says "There is a new VPS-1 entry-level model, and the configurations for the other models have shifted" [curl]:
     - VPS-1 2027 is 2 vCores / 4 GB / 40 GB at $5.35. Its Linux build is available only in US-WEST-OR.
     - VPS-2 2027 is 4/8/75. Its Linux build is out of stock in both datacenters; Windows is available.
   - Shared vCPU: the sources conflict. The VPS page says "VPS with shared resources"; the terms say "resources dedicated to its user".
   - Public Cloud: d2-8 and c3-8 are listed for US-EAST-VA-1 and US-WEST-OR-1; b3-8 for those plus 13 Local Zones. Live capacity is NOT VERIFIED.
   - Quotas are "limited for security reasons", with no numbers given.
6. **Automation and billing**
   - **VPS ordering and lifecycle:**
     - Order through POST /order/cart → /vps → /checkout.
     - /stop and /start are PRODUCTION; /rebuild ("reinstall") is BETA; /createSnapshot "requires the snapshot option" ($0.60/mo).
     - Cancelling is /terminate, then /confirmTermination with a "termination token sent by email", so it is not fully automatable.
   - **VPS billing terms:**
     - "for rent on a monthly basis"; prices are $7.60 monthly, or $7.22 / $6.46 a month on 6- and 12-month terms.
     - Whether a stopped VPS is billed: NOT VERIFIED.
   - **Public Cloud API and billing:**
     - Driven by the OVH API /cloud/project/{sn}/instance (create, stop, shelve, snapshot, DELETE) and by OpenStack.
     - "Shelved… You are only billed for the snapshot". Turned off: "You will still be billed the same price".
   - **Billing increment:** the sources conflict. The prices page says "billed per second, with a minimum… of one minute"; the US terms say "hourly increments, rounded up".
   - **Snapshot storage:** $0.0123 per GB per month.
   - **Flavors (US prices):**

     | Flavor | vCores | RAM | Disk | Hourly | Monthly |
     |---|---|---|---|---|---|
     | d2-8 | 4 | 8 GB | 50 GB | $0.0461 | $25.53 |
     | b3-8 | 2 | 8 GB | 50 GB NVMe | $0.0605 | 12-month plan only: $37.54 |
     | c3-8 | 4 | 8 GB | 100 GB NVMe | $0.1078 | 12-month plan only: $66.89 |

   - **Extra charges since 1 Oct 2026:** b3/c3 local storage at $0.0001721 per GB-hour, and public IPv4 at $0.00319 per hour.
7. **Company [curl]**
   - Founded 1999. Listed on Euronext Paris. The Klaba family holds 74.27%.
   - 2026:
     - 9–11% average price increase from 1 Apr
     - Public Cloud unbundling on 1 Oct (+1.4% to +21.9%)
     - acquired Gladia (31 Jul)
     - new CFO (1 Dec)

### C. Oracle Cloud Infrastructure: VM.Standard.E5.Flex and A1.Flex

**Prices** (Oracle price-list API, apexapps.oracle.com/pls/apex/cetools/api/v1/products/?currencyCode=USD):
- E5.Flex: OCPU $0.03 per hour, memory $0.002 per GB-hour. Confirmed.
- A1.Flex: $0.01 and $0.0015. Confirmed, after a free allowance.
- "1 OCPU on x86… = 2 vCPUs"; "1 OCPU on Arm A1 = … 1 vCPU" (https://docs.oracle.com/en-us/iaas/Content/Compute/References/computeshapes.htm).
- Arithmetic at 730 h/month: E5 with 2 OCPU (4 vCPU) and 8 GB = $55.48 a month.

1. **API**
   - Core Services API, version `20160918`, carried in the path (https://docs.oracle.com/en-us/iaas/Content/API/Concepts/usingapi.htm). Year released: NOT VERIFIED.
   - Policy: "12 months advance notice before the date of removing or changing an existing API… which would require you to update the code."
   - Last 12 months: no API version sunset. SDK and CLI breaking changes:
     - Python SDK 2.191.0 (2026-11-10): "`oci.core.models.Instances` has been removed"
     - Python SDK 2.178.0 (2026-06-08): `terminate_instance_and_wait_for_state` renamed
     - CLI 3.86.0 (2026-06-09) "[BREAKING]", affecting `instance terminate --wait-for-state`
     - CLI 3.73.1 (2026-01-27) "[BREAKING]"
     - Service change, 27 Jun 2026: audit events v1 deprecated for instance pools
2. **Tooling**
   - Terraform: `oracle/oci`, tier "partner", v9.15.0 (2026-11-25), github.com/oracle/terraform-provider-oci.
   - SDKs: Java, Python, TypeScript/JavaScript, .NET, Go and Ruby, plus the CLI and a PL/SQL SDK (https://docs.oracle.com/en-us/iaas/Content/API/Concepts/sdks.htm).
3. **SLA:** NOT VERIFIED (oracle.com/cloud/sla returns 403). Docs say only that SLAs are "monthly uptime percentages" and that claims go to the account manager "within 60 days".
4. **Reliability**
   - https://ocistatus.oraclecloud.com/ publishes no uptime percentage.
   - Its history RSS has no items in the last 90 days; the newest is from 5 Mar 2026.
   - Incidents found, both in us-ashburn-1:
     - Networking, about 20 h, 3–4 Mar 2026
     - VCN, about 18.5 h, 4–5 Mar 2026
5. **Availability**
   - Pay-as-you-go default limits per availability domain: E5 "6" OCPUs and "72 GB"; A1 "16" OCPUs and "96 GB" (https://docs.oracle.com/en-us/iaas/Content/General/Concepts/servicelimits.htm).
   - Capacity:
     - "Capacity might be limited for A1 shapes."
     - The out-of-host-capacity guidance is generic: "Change the shape… fault domain… Availability domain".
     - Live capacity is NOT VERIFIED.
   - Sign-up needs a credit card. Upgrading to paid puts a $100 authorization on the card and "can take a day or two".
6. **Automation and billing**
   - The API has LaunchInstance, InstanceAction STOP/SOFTSTOP, boot volume backup or custom image, and TerminateInstance.
   - Stopping pauses compute billing: "Standard shapes: Stopping an instance pauses billing" (https://docs.oracle.com/en-us/iaas/Content/Compute/Tasks/resource-billing-stopped-instances.htm). The boot volume still bills: $0.0255 per GB-month plus 10 VPU × $0.0017 = $0.0425 per GB-month.
   - Billing is "in one-second increments" with a one-minute minimum.
   - Backups go to Object Storage at $0.0255 per GB-month after 10 GB free. That backups are billed at this rate is NOT VERIFIED.
   - Egress: 10,240 GB per month free in North America and Europe, then $0.0085 per GB.
   - Preemptible capacity "costs 50% less". It "cannot start, stop, or reboot".
7. **Company**
   - Founded 1977. Public: ORCL on NYSE.
   - 2026:
     - $10B common stock plus $10B notes (closed 4 Nov)
     - the A1 Always Free allowance was halved to 1,500 OCPU-h and 9,000 GB-h; InfoQ (secondary) says this took effect 15 Jun 2026. Oracle sources conflict on this.

### D. Vultr: vc2-4c-8gb ($40/mo)

1. **API**
   - "Vultr API v2", versioned by path. Developer preview on 30 Jul 2020; GA on 28 Jan 2021: "API v2 has reached General Availability!" (https://blogs.vultr.com/API-v2-Has-Reached-General-Availability).
   - No written v2 deprecation policy. The only notice period found is for v1, in the 2021 post: "a minimum of 6 months notice prior to EOL".
   - v1 was "Deprecated and taken offline" (changelog, October 2023).
   - Last 12 months: the API changelog has no entries (its newest is Aug 2025). The release notes (https://docs.vultr.com/platform/release-notes) list:
     - "-sc1" plans deprecated (Feb/Mar 2026)
     - location-specific pricing added to List Plans
     - VPC2 removed from GoVultr 3.33.0 (Sep 2026) and Terraform v2.33.0 (Oct 2026); neither is labelled breaking
2. **Tooling**
   - Terraform: `vultr/vultr`, tier "partner", v2.33.2 (2026-10-14).
   - Official: govultr (Go), vultr-cli ("Official command-line tool") and vultr-node (JS). Python and PHP status NOT VERIFIED.
3. **SLA:** NOT VERIFIED (403). Historical only: the 2015 blog promised a "100% Uptime Service Level Agreement".
4. **Reliability:** NOT VERIFIED (status page 403). The JSON feeds show only current alerts: an NVMe maintenance in Seattle on Dec 1.
5. **Availability**
   - https://api.vultr.com/v2/plans: `"vcpu_count": 4, "ram": 8192, "disk": 160, "monthly_cost": 40, "hourly_cost": 0.055`. São Paulo is priced at $60. Note that 0.055 × 672 h = $36.96, not $40; this is unexplained.
   - Orderable now in 26 of 33 regions (`/v2/regions/{id}/availability`). It is missing in blr, itm, jnb, sao, scl, hnl and mxp.
   - Checks: a payment method is required (card with a "$0.00 deposit"). An account limit exists, with no default numbers published.
6. **Automation and billing**
   - The API has POST /v2/instances, /instances/halt, POST /v2/snapshots and DELETE /instances/{id}.
   - "Stopping an instance does not halt billing" (https://docs.vultr.com/support/platform/billing/are-stopped-instances-still-billed-on-vultr).
   - "The minimum billing unit is one hour", capped at 672 h per month.
   - Snapshots cost $0.05 per GB per month, on the compressed size.
7. **Company**
   - Founded 2014. Private: "the world's largest privately-held cloud infrastructure company", valued at $3.5B in Dec 2024 (https://blogs.vultr.com/financing2024).
   - 2026: location-based pricing, and a Chennai region announced. No official funding round or acquisition found.

### E. DigitalOcean: Basic Droplet 4 vCPU / 8 GB ($48/mo)

1. **API**
   - "DigitalOcean API", spec `version: "2.0"`, path /v2. Public beta 2014; out of beta 1 Apr 2015.
   - No API-specific policy. The general lifecycle page says "at least 1 month in advance" for minor retirements and "at least 6 months" for major ones, with "we attempt" and an "accelerate" clause (https://docs.digitalocean.com/platform/product-lifecycle/).
   - Last 12 months:
     - no API endpoint removals
     - doctl v2.0.0 breaking change (14 Oct 2026)
     - per-second billing from 1 Jan 2026
     - new "v5" Droplets without a monthly cap
     - snapshot regional copies billed from 1 Jan 2027
     - OS image EOLs
2. **Tooling**
   - Terraform: `digitalocean/digitalocean`, tier "partner", v2.109.0 (2026-11-20).
   - Official SDKs: Go (godo), Python (PyDo), TypeScript (DoTs) and doctl. Ruby DropletKit is "Deprecated".
3. **SLA**
   - "99.99% for each individual Droplet instance". Credit: "less than 99.99% | 100%", applied to the affected Droplet's charges (https://www.digitalocean.com/sla/cpu-droplets).
4. **Reliability**
   - No uptime percentage published.
   - 90 days: "Increased Error Rates in SFO3" on 19 Nov, 02:53–04:32 UTC, affecting Droplet create/manage and the API.
   - Before the window: Control Panel and API, 24–25 Aug (https://status.digitalocean.com/history.rss).
5. **Availability**
   - `s-4vcpu-8gb` costs "$0.07143 | $48.00" (https://www.digitalocean.com/pricing/droplets).
   - Basic Droplets are available in 11 regions. Availability of this exact size per region is NOT VERIFIED.
   - Payment-method verification is required.
   - Resource tier 1 allows "3 Droplets… up to $48". The starting tier for a new account is NOT VERIFIED.
6. **Automation and billing**
   - The API has POST /v2/droplets, actions `power_off` and `snapshot`, and DELETE.
   - "You are still billed for bundled-plan CPU Droplets that are powered off".
   - "billed per second with a minimum charge of 60 seconds or $0.01", capped at 672 h (verified myself).
   - Snapshots cost $0.06 per GB per month.
7. **Company**
   - Founded 2012. Public: NYSE DOCN.
   - 2026:
     - acquired Katanemo Labs (Apr)
     - GPU price change (Aug)
     - wind-down of legacy bare-metal CPU
     - about $888M equity offering
   - **MicroVMs** (https://docs.digitalocean.com/products/microvms/details/pricing/):
     - Price: "$0.022 per vCPU" and "$0.0085 per GiB" per hour, billed per second.
     - Status: GA on 17 Nov 2026, after a public preview from 9 Oct. Available only in MKC1.
     - Stopped: there is no stop state, only paused. "a paused MicroVM incurs storage charges only" ($0.05 per GiB-month).
     - It has an API (`/v2/microvms`), but no public IP.

### F. Akamai (Linode): Linode 8 GB ($48/mo)

1. **API**
   - "Linode API v4", plus `v4beta`, in the path. Year v4 was released: NOT VERIFIED.
   - No written notice period. Deprecated calls return HTTP 299 with a `warnings` array.
   - Last 12 months (https://techdocs.akamai.com/linode-api/changelog):
     - "full deprecation of LISH via SSH" for Identity and Access accounts (Dec 2025 / Mar 2026)
     - Linode Interfaces (9 Apr 2026): "legacy configuration profile interfaces can't be used" after an upgrade
     - IPv4 allocation limits from 28 Oct 2026
   - Only the 10 newest changelog entries are exposed, so the list is incomplete.
2. **Tooling**
   - Terraform: `linode/linode`, tier "partner", v4.10.0 (2026-11-19). README: "maintained by Linode".
   - SDKs: Go (linodego), "Official Python bindings", and linode-cli.
3. **SLA**
   - "99.99% monthly uptime for Covered Services". Credit: "pro-rata credit". Version v1.3, effective 27 Feb 2026 (https://www.akamai.com/legal/sla-compute).
4. **Reliability**
   - No uptime percentage published. No incident rated "major" or "critical" in the 90 days (https://status.linode.com/api/v2/incidents.json).
   - Cloud Manager and API: 21–23 Sep, intermittent.
   - Compute host issue: 5 Nov, 12:58–17:23.
   - Scheduled: API unavailable 16 Dec, 05:00–06:30 UTC.
5. **Availability**
   - g6-standard-4 shows "Linode 8GB", 4 vCPU, $0.072 per hour / $48 per month, `available: true` in all 33 regions (https://api.linode.com/v4/regions/availability).
   - Phone verification at sign-up. "A small number of accounts may require manual review". The default instance limit has no published number.
6. **Automation and billing**
   - The API has create, /shutdown, /backups (snapshot) or /images, and DELETE.
   - "Charges accrue… even if it's powered off".
   - Billing is hourly, "rounded up", and never above the monthly rate.
   - Backups for this plan cost $10 per month; images cost $0.10 per GB per month.
7. **Company**
   - Founded 2003. Acquired by Akamai (NASDAQ: AKAM) in March 2022 for about $900M.
   - 2026: from 1 Jul, uncapped hourly billing for G8 dedicated, GPU and extra IPv4. The rebrand to "Akamai Cloud" continues.

### G. Scaleway: DEV1-L and PLAY2-MICRO

1. **API**
   - Instance API `/instance/v1/zones/...` is still served. A new `v2alpha1` was added to the SDK on 2026-06-29, and the docs now show only v2alpha1.
   - Year v1 was released: NOT VERIFIED.
   - Policy [curl] (https://www.scaleway.com/en/developers/api/): "Versions are managed in the URI path". The older version "remains available for a period of time… notified and warned to move". No period is given.
   - Instance types go through End of Sales and then EOL with email notice. No number of days is given.
   - Last 12 months (changelog RSS): no Instance API sunset. DSA SSH keys "no longer supported" (12 Nov 2026).
   - Observed today: the Instance API returns `"monthly_price": 0.0` for these types; real prices come only from the Product Catalog API.
   - Earlier, outside the window: block volume creation via the Instance API ended 30 Apr 2025.
2. **Tooling**
   - Terraform: `scaleway/scaleway`, tier "partner-premier", v2.94.1 (2026-11-30).
   - SDKs: Go, Python, JS and the CLI.
3. **SLA [curl]:** "Other Instances SLO (DEV1, GP1, PLAY2…) — No SLO" (https://www.scaleway.com/en/virtual-instances/sla/). **Both plans you asked about have no SLA.**
4. **Reliability**
   - No uptime percentage published (https://status.scaleway.com/).
   - 90 days: FR-PAR-2 instance outbound connectivity on 16 Sep (about 1 h 35 m); Account API down on 30 Sep (about 5 h 13 m, major); several Block Storage and VPC incidents.
5. **Availability**
   - Both types are marked available. DEV1-L is listed in fr-par-1/2, nl-ams-1/2 and pl-waw-1/2; PLAY2-MICRO in those plus nl-ams-3 and pl-waw-3.
   - Prices [curl]: DEV1-L "€0.04284 / HOUR" (~€31.27); PLAY2-MICRO "€0.05508 / HOUR" (~€40.20). Storage and IPv4 are excluded.
   - Default quotas: DEV1-L 5 and PLAY2-MICRO 3 with payment validated; 10 and 5 with ID verified.
6. **Automation and billing**
   - The API has POST /servers, an action endpoint (`poweroff`, `terminate`, `backup`), snapshots, and DELETE.
   - "Billing pauses if you power off the Instance"; "attached storage or flexible IPv4s continue to be billed".
   - Billed "per hour of uptime". No monthly cap is stated.
   - Snapshots cost €0.000049 per GB-hour (about €0.036 per GB-month).
7. **Company**
   - Founded 1999 (sources conflict with 2000). "A subsidiary of the iliad Group".
   - 2026: price increase from 1 Jun; acquired Qarnot (10 Jul); new Italy region.

---

### Summary

| Provider | API version and year | Written deprecation policy | Breaking changes, last 12 months | SLA | Plan orderable today | Powered-off server billed |
|---|---|---|---|---|---|---|
| Hetzner | v1 (year NOT VERIFIED, likely 2018) | No notice period; changelog only (observed 1–12 months) | Yes, many removals (`datacenter` field, Datacenter endpoints 410, EC2 metadata routes, `deprecated` field) | 99.9%, credit up to 100% | **No**: CX33 "not available" | Yes |
| OVHcloud US | v1 1.0, plus v2 (VPS v1 only); year NOT VERIFIED | Partial: "specified period", no length; routes carry deletion dates (observed 3–6 months) | Route deletions (VPS veeam, catalog); Terraform resource deprecated | VPS 99.9%; PCI 99.99%, d2 99.95% | **No**: VPS-1 2026 out of stock; PCI flavors listed, capacity NOT VERIFIED | PCI yes (shelve: snapshot only); VPS NOT VERIFIED |
| OCI | 20160918 (year NOT VERIFIED) | Yes: 12 months | No API change; SDK/CLI renames and removals marked [BREAKING] | NOT VERIFIED (403) | Limits allow it (E5 6 OCPU, A1 16); capacity NOT VERIFIED | No compute charge; boot volume billed |
| Vultr | v2, GA 2021 | No for v2 (6 months stated for v1 only) | None in API changelog; -sc1 plans deprecated; VPC2 removed from SDK/TF | NOT VERIFIED (403) | Yes, 26 of 33 regions | Yes |
| DigitalOcean | v2, GA 2015 | General only: 1 month minor / 6 months major ("attempt") | None in API; doctl v2.0.0 breaking; billing model changes | 99.99%, 100% credit | Yes (Basic, 11 regions; slug per region NOT VERIFIED) | Yes |
| Akamai Linode | v4 (year NOT VERIFIED) | No (HTTP 299 warnings only) | Interfaces model change; LISH-SSH deprecation; IPv4 limits | 99.99%, pro-rata | Yes, all 33 regions | Yes |
| Scaleway | Instance v1 (year NOT VERIFIED); v2alpha1 added 2026 | Partial: "a period of time", no length | None for Instance API; DSA keys dropped; prices removed from Instance API | **None** for DEV1/PLAY2 | Yes (marked available, 6–8 zones) | Compute no; volumes and IPs yes |

### Not verified
- **API release years:** Hetzner v1, OVH v1 and v2, OCI 20160918, Linode v4 and Scaleway Instance v1.
- **SLAs:**
  - Vultr's current SLA and credit table, its status-page history and uptime (403).
  - The OCI compute SLA percentages and credits (403).
- **Live order tests (no account was used for any provider):**
  - whether the Hetzner API also blocks CX33 creation (would show 412 `resource_unavailable` or 422 `placement_error`)
  - whether Hetzner CPX is really blocked (the template text is ambiguous)
  - why CX/CAX are still blocked after the 27 Nov status notice closed, and when they return
  - live US capacity for OVH Public Cloud d2-8, b3-8 and c3-8
  - live E5/A1 capacity for a new OCI pay-as-you-go account
  - whether Scaleway's "available" means a new account can actually launch
- **Billing and termination:**
  - whether a powered-off OVH VPS is billed
  - whether OVH `DELETE /services/{id}` can end a VPS without the emailed token
  - OVH's billing increment (per second or hourly; sources conflict)
  - the exact OCI backup and custom-image storage rate
  - which OCI A1 free allowance applies (sources conflict)
  - why Vultr's $40 does not equal 672 × $0.055
- **Account limits:** default per-account server limits for Hetzner, Vultr, Linode and the DigitalOcean starting tier, and the OVH quota numbers and US ID rules.
- **Single items:**
  - whether OVH VPS vCPUs are shared (sources conflict)
  - Vultr official Python/PHP SDKs
  - a full Linode changelog for Dec 2025 to Aug 2026
  - a "CVE-2026-99999" Hetzner mitigation reported by the Hetzner agent (could not be confirmed, so dropped)
- **Not read with WebFetch:** the OVHcloud web pages and all scaleway.com pages were read with curl, not WebFetch.

## N13. Independent on-demand platforms

*On-demand products at Cloudflare, DigitalOcean, Railway, Render and others. Returned 2 December 2026.*

I could check most items on the providers' own pages. Two gaps matter most: Scaleway refused automated fetches (HTTP 403), so it is NOT VERIFIED. Cloudflare's status feed only reaches back to 20 November. Unless marked "(my calc)", every figure below is as the provider prints it. I worked out hourly figures as the per-second price × 3600 and monthly figures over 720 hours.

### A. Cloudflare Containers and Sandbox SDK

1. **Status.** Generally available since 13 April 2026. The changelog (https://developers.cloudflare.com/changelog/post/2026-04-13-containers-sandbox-ga/) says: "Cloudflare Containers and Sandboxes are now generally available." Some parts are still in public beta: the `durable_object` scheduling policy and filesystem snapshots (both 30 Sep 2026), and inbound TCP/gRPC (19 Nov 2026). The changelog is at https://developers.cloudflare.com/changelog/product/containers/.
   - Regions: none are listed. The docs say "Region:Earth". Regional and jurisdictional placement constraints were added on 5 Apr 2026 (changelog title only; that entry's own page returned 404).
2. **Price.** Your prices are confirmed (https://developers.cloudflare.com/containers/pricing/):
   - "$0.000020 per additional vCPU-second", "$0.0000025 per additional GiB-second" and disk "$0.00000007 per additional GB-second".
   - CPU is billed on active usage. Memory and disk are billed on the provisioned instance type, "in 10ms increments while actively running".
   - Charges stop when the instance sleeps. The Worker and Durable Object are billed separately.
   - A $5/month Workers Paid plan is required. It includes 375 vCPU-minutes, 25 GiB-hours of memory and 200 GB-hours of disk.
   - Egress: $0.025/GB in North America and Europe (1 TB included), $0.05 for Oceania, Korea and Taiwan, $0.04 elsewhere.
3. **Limits** (https://developers.cloudflare.com/containers/platform-details/limits/):
   - Largest predefined size is standard-4: 4 vCPU, 12 GiB, 20 GB. Custom types are capped at the same 4 vCPU, 12 GiB and 20 GB per instance; the page gives no ratio rule.
   - Account defaults: 15,000 concurrent vCPU, 60 TiB memory, 300 TB disk. "All instance size maximums and account limits on this page are defaults and can be increased."
   - Maximum run time: not stated.
   - Cold start (https://developers.cloudflare.com/containers/platform-details/architecture/): "Container cold starts can often be in the 1-3 second range."
   - Pause state: "All disk is ephemeral by default." Snapshots are in public beta. A Sandbox SDK sandbox sleeps after 10 minutes by default, and "All files are deleted" when it stops.
   - Addressing: no public IP. "A Container can only be accessed through its Durable Object." The Sandbox SDK offers preview URLs.
4. **Interface.**
   - REST: `GET /accounts/{account_id}/containers/applications/{application_id}/instances/{instance_id}`. Starting and stopping instances is done through the Worker/Durable Object binding (`ctx.container`) and Wrangler.
   - Sandbox SDK: npm `@cloudflare/sandbox` is at 1.0.3. Version 1.0 came out on 30 Sep 2026. Its changelog says "The deploy that moves an existing class to the new policy is one-way", and 0.x "receives bug and security fixes until 2026-12-31". Version 1.0 runs on the `durable_object` policy, which is still in public beta.
   - 9 Jun 2026: HTTP and WebSocket transports deprecated, "will not ship in future Sandbox SDK majors". No removal date and no stated policy.
   - Cloudflare API deprecation policy (https://developers.cloudflare.com/fundamentals/api/reference/deprecations/): no minimum notice, only "we will communicate when the API will no longer be available". No Containers entries.
   - No price changes found in the last 12 months.
5. **SLA** (https://www.cloudflare.com/business-sla/): "100% of the time without qualification", for Business-level customers. Containers and Workers are not named.
6. **Reliability.**
   - The status API (cloudflarestatus.com/api/v2/incidents.json) only covers 20 Nov to 2 Dec 2026. In that window: 5 major or critical incidents (Dashboard/API, Magic Transit, R2, email), none naming Containers or Sandbox. There were also 9 minor Workers or Durable Objects incidents.
   - Earlier in 2026: a 20 Feb outage of "6 hours and 7 minutes", caused by unintentionally withdrawn IP prefixes (blog.cloudflare.com).
   - 22 Oct 2026: Sandbox SDK 0.12.14 shipped after the eMudhra CA compromise.
   - No 2026 Cloudflare security breach found (search only).
7. **Company.** Public: "NYSE: NET" since 13 Sep 2019 (cloudflare.com/about-overview).

### B. DigitalOcean MicroVMs and Harness Runtime

**MicroVMs**

1. **Status.** "General availability in MKC1" on 17 Nov 2026; public preview from 9 Oct 2026 (https://docs.digitalocean.com/release-notes/microvms/). The only region is MKC1, "Kansas City, Missouri, USA".
2. **Price** (https://docs.digitalocean.com/products/microvms/details/pricing/). Your figures are confirmed:
   - "$0.022 per vCPU" and "$0.0085 per GiB" per hour.
   - "billed per second of running time", on the size you chose, only while the MicroVM is running.
   - Time spent "creating, pausing, resuming, or paused does not accrue compute charges".
   - Storage of $0.05/GiB-month (disk plus checkpoints) "accrue[s] whether the MicroVM is running or paused".
   - Egress "$0.01 per GiB", "with no free allowance". No plan fee is stated.
3. **Limits** (https://docs.digitalocean.com/products/microvms/details/limits/):
   - Only four sizes: 1/2 GiB/50 GiB disk, 2/4/80, 8/16/320 and 16/32/400. "Some sizes are not available on every plan." Only `linux/amd64` OCI images.
   - Idle timeout defaults to 5 minutes; "maximum idle timeout... between 1 and 4 hours". A command "has 40 seconds to finish".
   - Account limit counts running and paused MicroVMs; the number is not given.
   - State survives pause: "with its memory, files, and running processes intact."
   - Addressing: "do not support IPv6, Cloud Firewalls, or a public IP address". Each MicroVM gets "its own authenticated HTTPS URL", up to 10 URLs.
   - Resume time: not stated.
4. **Interface.**
   - REST under `/v2/microvms`: create, list, get, PATCH update, delete, pause, resume and checkpoints. Also `doctl compute microvm` from doctl v1.181.0.
   - The API reference contradicts itself: the create section says there is no update endpoint, but PATCH is listed.
   - No written deprecation policy on https://docs.digitalocean.com/reference/api/. The product has been out only since October, so there is no 12-month history.
5. **SLA.** The Droplet SLA is "99.99% for each individual Droplet instance" and does not mention MicroVMs. There is no MicroVMs entry on https://www.digitalocean.com/sla.
6. **Reliability** (status.digitalocean.com API, 3 Sep to 2 Dec): 1 major incident (Kubernetes, 27–28 Oct, about 3.7 hours). Nothing about MicroVMs or MKC1. On 19 Aug there was a critical "Major Service Interruption in MKC1" affecting GPU Droplets. Security incidents in 2026: not checked.
7. **Company.** Public, "NYSE: DOCN". It has reported Q3 2026 results.

**Harness Runtime**

- **Status.** Part of Managed Agents, "now available in public preview for all users" on 21 Sep 2026 (https://docs.digitalocean.com/release-notes/managed-agents/). Region: RIC1 only.
- **Price** (https://docs.digitalocean.com/products/managed-agents/agent-harness-runtime/details/pricing/): "$0.044 per vCPU-hour" on CPU actually consumed, "$0.0095 per GB-hour" on memory allocated, billed per second. Storage $0.05/GiB-month, egress $0.01/GiB.
- **Limits.** Sizes are `mars-1vcpu-1gb` up to `mars-16vcpu-32gb`, including `mars-4vcpu-8gb`. Up to 100 sessions per team; 744 hours of active compute per session per month; idle suspend after 15 minutes.
- **How it differs.** Harness Runtime is a managed agent-session service with built-in tools (Chromium), session history and fork, inference and Action Gateway billing. MicroVMs are a plain container-in-a-microVM. The docs never compare the two directly.

### C. Vercel Sandbox

1. **Status.** "Vercel Sandboxes are now generally available", 30 Jan 2026 (https://vercel.com/changelog/vercel-sandboxes-ga). Runs on Firecracker microVMs in 19 regions; the default is iad1.
2. **Price** (https://vercel.com/docs/vercel-sandbox/pricing, Pro, iad1):
   - Active CPU "$0.128/hour", billed on use. Provisioned memory "$0.0212/GB-hour", billed in 1-minute minimum increments.
   - $0.60 per million creations.
   - Stopped: "no CPU, no memory"; the automatic snapshot costs $0.08/GB-month.
   - Hobby is free within quotas: 5 CPU-hours and 420 GB-hours a month. Pro usage counts against its "$20/month credit".
   - Data transfer: Enterprise $0.15/GB; on Pro it is "Included in Flat Rate CDN".
3. **Limits.**
   - "Each vCPU includes 2 GB of memory" (1 vCPU, or an even number of vCPUs).
   - Maximum size: Pro 8 vCPU/16 GB, Enterprise 32/64. 64 GB disk.
   - Session: Pro 24 hours, Hobby 45 minutes. The limit resets each time the sandbox resumes.
   - Concurrency: Pro 10,000, Hobby 10.
   - Filesystem is saved on stop; persistence is the default. Up to 15 open ports. "Sandboxes start in milliseconds"; resume time not stated.
4. **Interface.**
   - REST: sandbox endpoints now exist as `/v2/sandboxes`, `/v3/sandboxes` and `/v4/sandboxes`.
   - npm `@vercel/sandbox` is at 5.1.0. Major versions in the last 12 months: 2.0.0 on 22 May 2026, 3.0.0 on 7 Aug, 4.0.0 on 12 Nov and 5.0.0 on 25 Nov.
   - Version 2 changed identifiers, the default persistence and pagination. `updateNetworkPolicy()` is deprecated.
   - The written REST deprecation policy is NOT VERIFIED (seen only in a search snippet).
5. **SLA** (https://vercel.com/legal/sla, the "Enterprise Service Level Agreement"): "available 99.99% of the time", covering content serving. "the API's or CLI" are excluded, and Sandbox is not named.
6. **Reliability** (vercel-status.com API, 3 Sep to 2 Dec): 7 major incidents. One concerned Sandbox: "Errors when starting Sandboxes from private Container Registry images", 24 Nov, about 46 minutes. There were 3 minor Sandbox incidents.
   - Security: April 2026. "The incident originated with a compromise of Context.ai, a third-party AI tool used by a Vercel employee." Non-sensitive environment variables were exposed. Closed on 16 Oct 2026 (https://vercel.com/kb/bulletin/vercel-april-2026-security-incident).
7. **Company.** Private. Series F of $300M at a $9.3B valuation, 30 Sep 2025 (vercel.com/blog/series-f).

### D. Railway

1. **Status.** Services carry no label. Railway Sandboxes ("isolated Linux VMs") also have no label; the changelog lists "Sandboxes…" on 5 Jun 2026 (title only). Sandboxes default to US West (us-west2).
2. **Price** (https://railway.com/pricing):
   - Services: $0.00000772 per vCPU-second and $0.00000386 per GB-second, on what the service actually uses. Volumes about $0.15/GB-month; egress $0.05/GB.
   - Plans: Hobby $5 (includes $5 of usage), Pro $20 per workspace (includes $20).
   - Sleeping services: "A slept service accrues no compute charges" (railway.com/guides/cut-idle-costs-serverless). Whether volumes are billed while asleep is not stated.
   - The pricing page says Free services sleep and Hobby and above are "always-on". The docs describe Serverless as a per-service toggle without naming plans.
   - Sandboxes (https://docs.railway.com/reference/pricing/plans): "$50/vCPU/month", "$50/GB/month", CPU billed on use. "Memory remains billable while a VM waits for work."
3. **Limits.**
   - Services: Pro up to 1,000 vCPU and 1 TB per service; Hobby 48/48.
   - Sandboxes: Hobby 8 vCPU/8 GB, Pro 24/24. Idle timeout 30 minutes by default, can be disabled. 50 (Hobby) or 100 (Pro) sandboxes per environment.
   - Checkpoints: "files are preserved, running processes are not."
   - Up to 10 public HTTPS domains.
4. **Interface** (https://docs.railway.com/reference/public-api):
   - GraphQL at `backboard.railway.com/graphql/v2`. "do not need to pin a version". A deprecated field is "removed only after it has been marked for a meaningful period" (no fixed period).
   - Rate limits: 1,000 requests/hour on Hobby, 10,000 on Pro.
   - No breaking-change entries found by changelog title.
5. **SLA.** Enterprise only: "contractual SLAs". No percentage is published.
6. **Reliability.**
   - status.railway.com shows a second figure per component, which I take to be the 90-day figure (label not confirmed): Compute 99.74%, Networking-Public 98.34%, API 99.91%, Builds 98.18%, Sandboxes 100.00%.
   - History for 3 Sep to 2 Dec: 49 incidents. Eight read as major outages; the severity is my reading of their titles. Examples: US West services down on 3 Oct, a platform outage on 23 Oct, builds failing in all regions on 20 Nov.
   - Security (https://blog.railway.com/p/incident-report-october-security-incident, 10 Nov): an attacker "exploited a previously unknown vulnerability in our build infrastructure" on 20 Oct. They decrypted "a subset of customer variables, for at most, 1.85% (~100,000) of workspaces." The investigation is ongoing.
7. **Company.** Private. "We raised $100M!" in a Series B (changelog, 23 Jan 2026). Investors include TQ Ventures, FPV, Redpoint and Compound.

### E. Render

1. **Status.** Services are not labelled. "Render Sandboxes is in public beta", since 11 Nov 2026 (https://render.com/docs/sandboxes). Regions are not stated.
2. **Price** (https://render.com/pricing):
   - Workspace plans: Hobby $0, Pro $25, Scale $499 a month. Compute is "prorated to the second".
   - Services are always on, for example 2c-8g $135/month and 4c-8g $175/month.
   - Sandboxes: "$0.12 per active CPU hour" plus provisioned memory: 2 GB $0.038/hour, 4c-8g $0.152/hour. Snapshot storage $0.08/GB-month.
   - "A suspended sandbox has no compute charges" (render.com/sandboxes).
   - Egress $0.15/GB above the included amount.
   - What a suspended service costs: NOT VERIFIED (only community posts).
3. **Limits.** Sandbox sizes up to 8c-16g, 40 GB disk each. Suspends after 15 minutes idle by default. Concurrency: Hobby 100, Pro and Scale 1,000. Starts "in under a second". "Sandboxes do not yet provide public URLs."
4. **Interface** (https://render.com/docs/api):
   - REST v1 at `api.render.com/v1`. "The API itself will maintain backward compatibility", but "Render's OpenAPI spec is subject to change". No notice period.
   - Sandboxes are used through the CLI and the TypeScript and Python SDKs.
   - Possibly breaking: 26 Aug 2026 "New compute plans, and new IDs for existing plans" (title only).
5. **SLA.** Enterprise: "Contractual uptime SLAs". No percentage is published.
6. **Reliability** (status.render.com API, 3 Sep to 2 Dec): 2 major incidents. All-region builds and deploys not starting on 14 Oct, about 2.8 hours; Oregon deploy failures on 25 Sep, about 12 minutes. Security in 2026: not checked.
7. **Company.** Private, San Francisco. A "$100M" Series C extension "valuing the company at $1.5B", total "$258M", 17 Feb 2026 (render.com/blog/series-c-extension).

### F. Fly.io

- **Stopped or suspended cost** (https://docs.fly.io/about/pricing): "Only the Machine's root file system is billed while it's stopped", at "$0.15/GB/month of rootfs" (rootfs size comes from the image). Suspended Machines share the same pricing row. Volumes cost "$0.15/GB/month… including while… attached to a stopped Machine".
- **Your example:** a stopped 4 vCPU/8 GB Machine with a 50 GB volume costs $7.50/month plus $0.15 × rootfs GB (my calc). No compute is charged.
- **Suspend limit:** still "≤ 2 GB" memory, plus no swap and no schedule; "For larger memory sizes, suspend is discouraged" (https://docs.fly.io/reference/suspend-resume).

### G. EU providers

- **Scaleway Serverless Containers:** NOT VERIFIED. Both the pricing page and the limits page returned HTTP 403.
- **OVHcloud:**
  - It has no per-second scale-to-zero container product with a public price. Serverless Containers appears on OVHcloud Labs as "Alpha: opens soon", "Dec 2026", in "Paris (EU-WEST-PAR)", "free during Alpha", "Scale to zero, pay nothing while idle" (https://labs.ovhcloud.com/en/). The 19 Nov 2026 AI Summit post lists it only under the Labs pre-launch channel.
  - The nearest live product is AI Deploy, billed "per minute". Nothing is charged in STANDBY (scaled to zero) or STOPPED, and examples use "0,03€ / hour per CPU" (docs.ovhcloud.com AI Deploy billing). Release stage not stated.

### H. Other providers the search turned up

- **Yandex Cloud Serverless Containers** (https://yandex.cloud/en/docs/serverless-containers/pricing):
  - $0.0466393368 per vCPU-hour and $0.0310655688 per GB-hour, time "rounded up to a multiple of 100 ms", plus $0.155 per million invocations.
  - Free each month: 5 vCPU-hours and 10 GB-hours. You pay "only… for the container invocations". USD prices apply to the Serbian and Dubai entities.
  - Limits: 8 GB RAM per instance, requests up to 1 hour, 10 instances and 10 CPUs per availability zone. Maximum vCPU per instance not stated.
- The search also showed only providers you excluded, plus one blog citing "Rapids", whose standing I could not establish.

### Summary table
At 100% CPU. Hourly figures are my calc; "(sandbox)" rows are sandbox products, not the provider's general services.

| Product | $/vCPU-h | $/GiB-h | 2 vCPU + 8 GiB /h | 4 vCPU + 8 GiB /h | Billed when paused/stopped | Status | API deprecation policy | SLA |
|---|---|---|---|---|---|---|---|---|
| Cloudflare Containers | 0.072 (active) | 0.009 (provisioned) | 0.220 (standard-3, with disk) | 0.365 custom 4/8/20; 0.401 standard-4 (12 GiB) | Nothing while asleep; disk is wiped | GA 13 Apr 2026 (snapshots and DO policy beta) | No minimum notice; SDK 0.x fixed to 31 Dec 2026 | Business 100%; Containers not named |
| DO MicroVMs | 0.022 (running) | 0.0085 | Size not offered: 2/4 = 0.078, 8/16 = 0.312 | Size not offered: same | $0.05/GiB-month disk plus checkpoints | GA 17 Nov 2026, MKC1 only | None found | None (Droplet 99.99% excludes it) |
| DO Harness Runtime | 0.044 (consumed) | 0.0095/GB | Not offered: 2/4 = 0.126 | 0.252 | Storage $0.05/GiB-month | Public preview since 21 Sep 2026 | None found | None found |
| Vercel Sandbox (iad1) | 0.128 (active) | 0.0212/GB | Not offered: 2/4 = 0.341 | 0.682 | Snapshot $0.08/GB-month | GA 30 Jan 2026 | Endpoint versions v2 to v4; SDK 4 majors in 2026 | Enterprise 99.99%; API excluded; Sandbox not named |
| Railway services | 0.0278 (used) | 0.0139/GB (used) | 0.167 | 0.222 | Sleeping: no compute (volumes not stated) | No label | Fields removed after "a meaningful period" | Enterprise contractual, no % |
| Railway Sandboxes | ~0.069 (active) | ~0.069/GB (held) | ~0.694 | ~0.833 | Memory billed while idle; destroyed = nothing | No label | Same as above | Same as above |
| Render Sandboxes | 0.12 (active) | 0.019/GB | Not offered: 2c-4g = 0.316 | 0.632 | No compute; snapshot $0.08/GB-month | Public beta since 11 Nov 2026 | "will maintain backward compatibility" | Enterprise contractual, no % |
| Render services | Monthly only | Monthly only | $135/month (~0.188/h) | $175/month (~0.243/h) | Suspended: NOT VERIFIED | No label | Same as above | Same as above |
| Fly.io Machines | (yours) | (yours) | (yours) | (yours) | Rootfs plus volume at $0.15/GB-month; suspend needs ≤2 GB | (yours) | (yours) | (yours) |
| Yandex Serverless Containers | 0.0466 | 0.0311/GB | 0.342 | 0.435 (vCPU maximum not stated) | Invocations only | No label | Not checked | Not checked |

### Not verified
- **Scaleway:** pricing and limits (HTTP 403).
- **Cloudflare:** status before 20 Nov 2026; whether the Business SLA covers Containers; maximum run time; the removal date for Sandbox SDK features deprecated in June (seen only in a search snippet); founding year.
- **DigitalOcean:** API deprecation policy; per-account MicroVM limit; resume time; whether paused storage is billed on provisioned or used disk; where RIC1 is; 2026 security incidents; founding year.
- **Vercel:** the written REST versioning policy (seen only in a search snippet); resume time; Python SDK version.
- **Railway:** volume billing while asleep; which plans can use Serverless; Sandboxes' status label and destroy API; incident severities and durations (inferred from titles); what the uptime labels mean; founding year.
- **Render:** what a suspended service costs; SLA percentage; Sandbox regions, maximum run time and REST API; 2026 security incidents; founding year.
- **Fly.io:** prices of the 4x presets (not on the page); whether suspend is refused or only discouraged above 2 GB.
- **OVHcloud:** Serverless Containers price and opening date; AI Deploy memory price and release status.
- **Yandex:** maximum vCPU per instance; status and SLA.

## N14. Hyperscaler on-demand products

*On-demand products at AWS, Azure, Google, Oracle and IBM. Returned 2 December 2026.*

I checked the seven product families against provider pages and price APIs I opened today (2026-12-02). For figures where the provider page was unreadable I give no number, and they are listed under "Not verified" at the end.

Several new products turned up inside the listed families and matter for "create, stop and delete by API". I included them briefly: **Lambda MicroVMs** (June 2026), **AgentCore Runtime Instances**, **Cloud Run instances** (Preview) and **Azure Container Apps Sandboxes**.

---

### A. AWS Fargate on ECS, and Fargate Spot

1. **Status.** Launched Nov 29, 2017, "Fargate is available in US East (N. Virginia) with other regions coming soon" ([What's New](https://aws.amazon.com/about-aws/whats-new/2017/11/introducing-aws-fargate-a-technology-to-run-containers-without-managing-infrastructure)). Fargate Spot: "Beginning on December 3, 2019, the Fargate Spot capacity provider is supported" ([deprecation changelog](https://docs.aws.amazon.com/AmazonECS/latest/developerguide/platform-versions-retired.html)).
2. **Price, us-east-1.** From the AWS price list API (publicationDate 2026-11-25) ([AmazonECS offer file](https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/AmazonECS/current/us-east-1/index.json)):
   - x86: "AWS Fargate - vCPU" $0.04048/h and "AWS Fargate - Memory" $0.004445/GB-h.
   - ARM: $0.03238 and $0.00356.
   - Ephemeral storage: $0.000111/GB-h.
   - Billing: "Pricing is calculated per second with a 1-minute minimum." Windows: "per second with a 5-minute minimum." Storage: "20 GB of ephemeral storage is available for all Fargate Tasks and Pods by default." Commitment: "Savings Plans offer savings of up to 50%." No Fargate free tier is stated. ([pricing page](https://aws.amazon.com/fargate/pricing/))
   - Spot, us-east-1: vCPU-Hours $0.01292852, GB-Hours $0.00141965, ARM $0.01034154 and $0.00113699 ([spot JSON](https://dftu77xade0tc.cloudfront.net/fargate-spot-prices.json)). The file does not call itself Spot, and its version stamp is 20190730194642. Notice: "a two-minute warning is sent… as a task state change event to Amazon EventBridge and as a SIGTERM signal" ([capacity providers](https://docs.aws.amazon.com/AmazonECS/latest/developerguide/fargate-capacity-providers.html)).
   - Idle: no idle rate is stated.
3. **Limits.**
   - Size: up to "16384 (16 vCPU)… Between 32 GB and 120 GB", or "32768 (32 vCPU)… 60 GB, 120 GB, 244 GB". 4 vCPU allows "Between 8 GB and 30 GB" ([task sizes](https://docs.aws.amazon.com/AmazonECS/latest/developerguide/fargate-tasks-services.html)).
   - Storage: EBS and EFS volumes are supported (same page).
   - Run time: no maximum is stated. Tasks are stopped at platform-revision retirement; the wait "has a default of 7 days… you can choose to configure the wait period to 14 days" ([task maintenance](https://docs.aws.amazon.com/AmazonECS/latest/developerguide/task-maintenance.html)).
   - Start-up: no time is stated. With SOCI, "containers only spend a few seconds on the image pull."
   - New-account quotas: "Fargate On-Demand vCPU resource count | Each supported Region: 6", and the same for Spot. "New AWS accounts might have initial lower quotas" ([quotas](https://docs.aws.amazon.com/general/latest/gr/ecs-service.html)).
   - Pause/resume: not offered in any page read.
4. **API.**
   - Version 2014-11-13, from the SDK model ([PHP SDK](https://docs.aws.amazon.com/aws-sdk-php/v3/api/api-ecs-2014-11-13.html)).
   - AWS-wide policy: "at least 12 months' prior notice before discontinuing a material functionality of a Service", with exceptions for emergency, IP claims and law ([AWS Customer Agreement §1.5](https://aws.amazon.com/agreement/), updated Oct 29, 2026). I found no AWS-wide written API backward-compatibility policy.
   - Last 12 months: Linux platform version 1.3.0 had a deprecation date of "June 15, 2026".
5. **SLA.** Multi-AZ Monthly Uptime 99.99% "for… all tasks or pods deployed concurrently across two or more AZs". Task/Pod SLA 99.5% ([ECS SLA](https://aws.amazon.com/ecs/sla/), updated May 25, 2022).
6. **Tooling.** Terraform `aws_ecs_task_definition` exists ([provider doc](https://github.com/hashicorp/terraform-provider-aws/blob/main/website/docs/r/ecs_task_definition.html.markdown)). AWS SDKs at GA: CLI v2, C++, Go v2, Java 2.x, JavaScript 3.x, Kotlin, .NET 4.x, PHP 3.x, Python (Boto3), Ruby 3.x, SAP ABAP, Rust, Swift ([support matrix](https://docs.aws.amazon.com/sdkref/latest/guide/version-support-matrix.html)).

### B. AWS Lambda (Event Functions), Managed Instances, MicroVMs

1. **Status.** "AWS Lambda is now generally available for production use", Apr 9, 2015 ([What's New](https://aws.amazon.com/about-aws/whats-new/2015/04/aws-lambda-brings-scalable-event-computing-to-mobile-and-iot-backends)).
   - **Lambda Managed Instances (LMI)**: posted Nov 30, 2025, "is now available in…" five regions, with no GA or preview label ([What's New](https://aws.amazon.com/about-aws/whats-new/2025/11/aws-lambda-managed-instances)).
   - **Lambda MicroVMs**: posted Jun 22, 2026, "available today", with no GA or preview label ([What's New](https://aws.amazon.com/about-aws/whats-new/2026/06/aws-lambda-microvms)).
2. **Price, us-east-1** ([Lambda offer file](https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/AWSLambda/current/us-east-1/index.json), 2026-11-25):
   - Event Functions: Tier-1 compute $0.0000166667/GB-s on x86 ($0.06/GB-h) and $0.0000133334 on ARM. Requests $0.20 per million. "512 MB of ephemeral storage is available… at no additional cost." Free tier: "one million requests and 400,000 GB-seconds per month". "You can reduce costs by using Compute Savings Plans" ([pricing](https://aws.amazon.com/lambda/pricing/)). There is no separate vCPU price: "At 1,769 MB, a function has the equivalent of one vCPU" ([quotas](https://docs.aws.amazon.com/lambda/latest/dg/gettingstarted-limits.html)). Idle time between invocations is not billed.
   - LMI: "Standard EC2 instance pricing applies" plus a management fee "at 15% for CPU instance types and 9.75% for GPU" plus $0.20 per million requests. Without traffic it "scales to the minimum number of execution environments you configure", and it "launches three instances by default" ([LMI docs](https://docs.aws.amazon.com/lambda/latest/dg/lambda-managed-instances.html)).
   - MicroVMs: x86 $0.0000326557/vCPU-s and $0.0000043235/GB-s; ARM $0.0000276944 and $0.0000036667. Snapshot storage $0.0001111111/GB-h, write $0.0038/GB, read $0.00155/GB. "Compute usage is billed per second", and "While suspended, you pay only snapshot storage charges" ([running MicroVMs](https://docs.aws.amazon.com/lambda/latest/dg/microvms-launching.html)).
   - Spot: none found for any Lambda mode.
3. **Limits.**
   - Event Functions: "128 MB to 10,240 MB". Timeout "1,800 seconds (30 minutes)". `/tmp` "Between 512 MB and 10,240 MB". Concurrency default 1,000, and "New AWS accounts have reduced concurrency and memory quotas" ([quotas](https://docs.aws.amazon.com/lambda/latest/dg/gettingstarted-limits.html)).
   - LMI: "up to 32 GB of memory and 16 vCPUs" ([Mar 27, 2026](https://aws.amazon.com/about-aws/whats-new/2026/03/lambda-32-gb-memory-16-vcpus)); timeout up to 5,400 s for async and event-source invocations.
   - MicroVMs: baseline sizes from 0.5 GB / 0.25 vCPU to "8 GB memory, 4 vCPU" (peak 32 GB / 16 vCPU, 128 GB disk), at "2 GB = 1 vCPU" ([images](https://docs.aws.amazon.com/lambda/latest/dg/microvms-images.html)). Lifetime "Range: 1–28,800 seconds (8 hours)" counts running and suspended time. Suspend and resume keep state: "Lambda restores memory and disk state". Memory quota is 2,048 GB in us-east-1.
4. **API.**
   - Versions: Lambda 2015-03-31 ([SDK](https://docs.aws.amazon.com/aws-sdk-php/v3/api/api-lambda-2015-03-31.html)); MicroVMs 2025-09-09 ([SDK](https://docs.aws.amazon.com/aws-sdk-php/v3/api/api-lambda-microvms-2025-09-09.html)).
   - Policy: the AWS 12-month clause above. Runtimes get "At least 180 days before deprecation" notice ([runtime policy](https://docs.aws.amazon.com/lambda/latest/dg/runtime-support-policy.html)).
   - Runtimes deprecated in the last 12 months: python3.9 (Dec 15, 2025), ruby3.2 (Mar 31, 2026), nodejs20.x (Apr 30, 2026), provided.al2 (Jul 31, 2026), python3.10 (Oct 31, 2026), dotnet8 and dotnet9 (Nov 10, 2026). Creates are blocked from Jul 29, 2027 and updates from Aug 31, 2027.
   - MicroVM base images: "DEPRECATED (60 days)… EXPIRING (30 days)… EXPIRED – Cannot build or run."
5. **SLA.** "at least 99.95%" per region ([Lambda SLA](https://aws.amazon.com/lambda/sla/), May 5, 2022). LMI and MicroVMs are not mentioned in it.
6. **Tooling.** Terraform `aws_lambda_capacity_provider` (LMI) exists ([doc](https://github.com/hashicorp/terraform-provider-aws/blob/main/website/docs/r/lambda_capacity_provider.html.markdown)). SDKs are the same as AWS above, and include `boto3.client("lambda-microvms")`.

### C. Amazon Bedrock AgentCore Runtime, Code Interpreter, Browser

1. **Status.** "Amazon Bedrock AgentCore is now generally available" in October 2025, after a preview in July 2025. The "Instances" compute type was added in August 2026 ([release notes](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/release-notes.html)).
2. **Price** ([pricing](https://aws.amazon.com/bedrock/agentcore/pricing/)):
   - Runtime microVMs v2, x86: "$0.1505 per vCPU-hour (consumption)" and "$0.0199 per GB-hour". ARM: $0.1276 and $0.0169.
   - Committed baseline: x86 $0.1176 / $0.0156, ARM $0.0997 / $0.0132. No commitment amount or term is stated.
   - Billing: "Billing is calculated per second, using actual CPU and memory consumption, with a 1-second minimum". "128MB minimum memory billing applies."
   - What is billable: CPU "scales to zero during I/O wait", but the session "spans from microVM ready, initialization, active processing, idle periods, until session termination". Idle memory is reclaimed after 120 s on v2.
   - Code Interpreter and Browser: "$0.0895 per vCPU-hour" and "$0.00945 per GB-hour". "I/O wait and idle time is free, if no other background process is running."
   - Runtime Instances: the EC2 price plus a management fee that is "a percentage of the EC2 On-Demand price" (12% in the example, 7.8% for G-series). Billed "from provisioning (boot) until the instance is stopped or terminated", with "an approximately 1-minute minimum".
   - Free tier: only "up to $200 in Free Tier credits" for new AWS customers. Spot: none found.
3. **Limits** ([quotas](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/bedrock-agentcore-limits.html)):
   - Size: "2 vCPU/8 GB (default), up to 8 vCPU/32 GB with resource configurations".
   - Run time: maximum session duration 8 hours on microVMs; Instances up to 14 days. Idle timeout default 15 minutes.
   - Quotas: active sessions 5,000 in us-east-1; new sessions 25 TPS.
   - Storage: session storage 1 GB. Managed session storage (public preview, March 2026) persists the filesystem "across stop and resume cycles", 1 GB, 14-day retention. Memory is not kept: idle "terminates the execution environment".
   - Code Interpreter: 2 vCPU/8 GB and 10 GB disk. Browser: 1 vCPU/4 GB.
4. **API.** Only the AWS-wide 12-month clause applies. In the last 12 months: Oct 2026 "AgentCore CLI v1.0.0" breaking changes (CLI only); Aug 2026 quota consolidation; Nov 2026 managed-policy scope change. No API retirement was found.
5. **SLA.** NOT VERIFIED. `aws.amazon.com/bedrock/agentcore/sla/` returned 404, and the [Bedrock SLA](https://aws.amazon.com/bedrock/sla/) does not mention AgentCore.
6. **Tooling.** Terraform `aws_bedrockagentcore_agent_runtime` and `aws_bedrockagentcore_code_interpreter` exist ([doc](https://github.com/hashicorp/terraform-provider-aws/blob/main/website/docs/r/bedrockagentcore_code_interpreter.html.markdown)). SDKs are the AWS set.

### D. Google Cloud Run

1. **Status.** "Cloud Run (fully managed) is now Generally Available (GA)" on Nov 14, 2019. Worker pools went GA on Apr 14, 2026. "Cloud Run instances are available in Preview" since Aug 25, 2026 ([release notes](https://docs.cloud.google.com/run/docs/release-notes)).
2. **Price.**
   - The pricing page could not be read; it returned only its title.
   - Instance-based, us-central1: "$0.000018 per vCPU-second" ($0.0648/h) and "$0.000002 per GiB-second" ($0.0072/h) ([CUD doc](https://docs.cloud.google.com/run/cud)).
   - Committed use discounts: 28% (1 year) and 46% (3 years) for instance-based services, jobs and worker pools; 17% for request-based. The 3-year example is "$0.00000972 per vCPU-second".
   - Idle: request-based services are "only charged when they process requests, when they start, and when they shut down". Instance-based services are "charged for the entire lifecycle of each instance". "All Cloud Run jobs use instance-based billing", and worker pools are billed for the whole lifecycle ([billing settings](https://docs.cloud.google.com/run/docs/configuring/billing-settings)).
   - Free tier, request-based: "2 million requests… 360,000 GB-seconds… 180,000 vCPU-seconds" ([free tier](https://docs.cloud.google.com/free/docs/free-cloud-features)).
   - Spot: none found.
3. **Limits** ([quotas](https://docs.cloud.google.com/run/quotas)).
   - Size: 8 vCPU and 32 GiB per instance.
   - Run time: request timeout 60 minutes; jobs "168 hours (7 days)".
   - Start-up: "Startup timeout, in minutes | 4". This is a limit, not a measured start time.
   - Quota: 100 instances per project and region.
   - Disk: an in-memory writable filesystem limited by memory. NFS volume mounts are documented for services.
   - Instances (Preview): stopping "terminates the active container runtime, deleting all in-memory files", and they "don't have persistent disk storage" ([instances](https://docs.cloud.google.com/run/docs/instances/create-and-manage-instances)).
   - Pause/resume with state: none found.
4. **API.** `run.googleapis.com`, versions v1 and v2. v2 resources include instances, jobs, services and workerPools ([REST](https://docs.cloud.google.com/run/docs/reference/rest)). Policy: "Google will notify Customer at least 12 months before… significantly modifying a Customer-facing Google API in a backwards-incompatible manner". This "does not apply to… pre-general availability Services" ([Terms §1.4(e)](https://cloud.google.com/terms)). The release notes show no deprecation or retirement entries between Dec 2025 and Nov 2026.
5. **SLA.** NOT VERIFIED; the SLA page was unreadable.
6. **Tooling.** Terraform `google_cloud_run_v2_worker_pool` exists ([doc](https://github.com/hashicorp/terraform-provider-google/blob/main/website/docs/r/cloud_run_v2_worker_pool.html.markdown)). Client libraries: Go, Node.js, Java, PHP, Python, Ruby, .NET ([APIs](https://docs.cloud.google.com/run/docs/apis)).

### E. Azure Container Apps (ACA) and Azure Container Instances (ACI)

1. **Status.**
   - ACA GA date: not verified. Dynamic sessions: the Learn page carries no preview label.
   - Sandboxes: a "first-class resource type (`Microsoft.App/SandboxGroups`)" ([overview](https://learn.microsoft.com/en-us/azure/container-apps/sandboxes-overview)); status is not stated there.
   - ACI: "general availability" on Apr 25, 2018 ([blog](https://azure.microsoft.com/en-us/blog/azure-container-instances-now-generally-available/)).
   - ACI Spot: "is in preview and is not recommended for production" ([Spot](https://learn.microsoft.com/en-us/azure/container-instances/container-instances-spot-containers-overview)).
2. **Price, eastus** ([retail API, ACA](https://prices.azure.com/api/retail/prices?$filter=serviceName%20eq%20'Azure%20Container%20Apps'%20and%20armRegionName%20eq%20'eastus')).
   - ACA consumption: vCPU Active $0.000024/s ($0.0864/h), vCPU Idle $0.000003/s ($0.0108/h). Memory Active and Idle are both $0.000003/GiB-s ($0.0108/h). Requests $0.40 per million.
   - ACA dynamic sessions: $0.03/h, billed "from the time it's allocated until it's deallocated in increments of one hour".
   - ACA Sandboxes: storage Hot $0.12 and Cold $0.026 per GiB-month (effective 2026-12-01). "Sandboxes follow the same pay-per-second pricing as Consumption Plan", and "You pay no CPU or memory fees when sandboxes are stopped."
   - ACA free grant, per subscription per month: "180,000 vCPU-seconds… 360,000 GiB-seconds… 2 million HTTP requests". "When a revision is scaled to zero replicas, no resource consumption charges are incurred" ([billing](https://learn.microsoft.com/en-us/azure/container-apps/billing)).
   - ACI ([retail API](https://prices.azure.com/api/retail/prices?$filter=serviceName%20eq%20'Container%20Instances'%20and%20armRegionName%20eq%20'eastus')): $0.0405/vCPU-h and $0.00445/GB-h. Spot $0.01215 and $0.001335.
   - ACI billing rules: "by the second", and "charged based on the vCPU request… rounded up to the nearest whole number". Memory is rounded "to the nearest tenths place" ([pricing](https://azure.microsoft.com/en-us/pricing/details/container-instances/)).
   - ACI Spot: "may be preempted at any time". No notice period is stated, and evicted groups "are automatically restarted".
   - Commitment: "Azure savings plan for compute", 1 or 3 years, with no percentage shown.
3. **Limits.**
   - ACA consumption: up to "4.0 / 8.0Gi" at a fixed 1:2 ratio; "Consumption only environment… maximum of 2 cores and 4Gi" ([containers](https://learn.microsoft.com/en-us/azure/container-apps/containers)). No run-time cap is stated.
   - ACA Sandboxes: up to 3XL, 16 cores / 32 GiB / 320 GiB disk. "Snapshot full state including memory and disk." "Sub-second startup." SDKs for Python, TypeScript and .NET.
   - ACI: "Max CPU 31 | Max Memory 240 GB | Storage 50"; "Standard sku cores… per region per subscription | 100" ([limits](https://learn.microsoft.com/en-us/azure/container-instances/container-instances-resource-and-quota-limits)). The FAQ says 32 vCPU / 256 GB.
   - ACI Spot: 4 vCPU / 16 GB, in East US 2, West Europe and West US only, with a default quota of 10 vCPU.
   - ACI stop: "It doesn't preserve container state… billing stops" ([stop/start](https://learn.microsoft.com/en-us/azure/container-instances/container-instances-stop-start)).
4. **API.** Both use api-version 2026-07-01 ([ACA](https://learn.microsoft.com/en-us/rest/api/resource-manager/containerapps/container-apps/create-or-update), [ACI](https://learn.microsoft.com/en-us/rest/api/container-instances/container-groups/create-or-update)). Policy: after a breaking-change version, stable versions "remain available for at least three years"; preview versions can end "as early as 90 days" after a newer version ([versioning](https://learn.microsoft.com/en-us/azure/developer/intro/azure-service-sdk-tool-versioning)). Separately, "minimum of 12 months' notification prior to ending support" ([Modern Lifecycle](https://learn.microsoft.com/en-us/lifecycle/policies/modern)). No first-party record of a retirement in the last 12 months was found.
5. **SLA.** ACA "&lt; 99.95% → 10%"; ACI Container Group "&lt; 99.9% → 10%" ([Microsoft SLA, Dec 2026 docx](https://www.microsoft.com/licensing/docs/view/Service-Level-Agreements-SLA-for-Online-Services)).
6. **Tooling.** Terraform `azurerm_container_app` and `azurerm_container_group`, the latter with "`priority`… `Regular` and `Spot`". .NET libraries: Azure.ResourceManager.AppContainers 1.6.0 and ContainerInstance 1.4.0.

### F. Oracle Cloud Container Instances

1. **Status.** "Container Instances is now available", Dec 06, 2022, API 20210415 ([release note](https://docs.oracle.com/iaas/releasenotes/changes/7753af6a-09d6-4308-8ec0-2bbdd269cde6)).
2. **Price.**
   - The docs say "billing depends on the shape… standard shapes which pause billing when a container instance stops" ([overview](https://docs.oracle.com/en-us/iaas/Content/container-instances/overview-of-container-instances.htm)). Whether there is any surcharge on top of the shape price is NOT VERIFIED; Oracle's pricing page returned 403.
   - Price API ([B93113](https://apexapps.oracle.com/pls/apex/cetools/api/v1/products/?currencyCode=USD&amp;partNumber=B93113)):
     - E4: $0.025 per OCPU-h and $0.0015 per GB-h.
     - E5: $0.03 and $0.002.
     - A1: $0.01 and $0.0015, free for the first 3,000 OCPU-h and 18,000 GB-h.
   - "1 OCPU on x86… = 2 vCPUs" and "1 OCPU on Arm A1… = 1 vCPU". Flexible shapes "are billed at a per-second granularity with a one-minute minimum" ([compute shapes](https://docs.oracle.com/en-us/iaas/Content/Compute/References/computeshapes.htm)); this is stated for Compute, not for Container Instances specifically.
   - Spot/preemptible: none found for Container Instances.
3. **Limits.** Shapes: CI.Standard.E4.Flex up to 64 OCPU / 1024 GB; E5 up to 94 OCPU / 1504 GB; A1 up to 76 OCPU / 488 GB. Ephemeral storage 15 GB ([shapes](https://docs.oracle.com/en-us/iaas/Content/container-instances/container-instance-shapes.htm)). Pay As You Go limits: E4 "6" OCPU and "96 GB" per availability domain, shared with Compute ([limits](https://docs.oracle.com/iaas/Content/General/service-limits/default.htm)). Run time, start-up time, persistent volumes and whether state is kept on stop are not stated.
4. **API.** Versions are in the path (e.g. 20160918). "12 months advance notice before the date of removing or changing an existing API" ([API docs](https://docs.oracle.com/en-us/iaas/Content/API/Concepts/usingapi.htm)). No Container Instances changes appear in the release notes after Mar 2024 or in the service change announcements.
5. **SLA.** NOT VERIFIED (403).
6. **Tooling.** Terraform `oci_container_instances_container_instance` exists. SDKs: Java, Python, TypeScript/JavaScript, .NET, Go, Ruby, and PL/SQL ([SDKs](https://docs.oracle.com/en-us/iaas/Content/API/Concepts/sdks.htm)).

### G. IBM Cloud Code Engine

The standard plan text in IBM's Global Catalog API says $0.000032/vCPU-s, $0.0000033/GB-s and $0.50 per million requests, with the first 100,000 vCPU-s, 200,000 GB-s and 100,000 requests free ([catalog plan](https://globalcatalog.cloud.ibm.com/api/v1/2ad2fdd0-bba5-11ea-8966-5d6402fed1c7/plan)). That plan's pricing record, effective 2026-12-01, shows different figures: multi-tenant vCPU-hour $0.1235, GB-hour $0.0128 and $0.538 per million calls ([pricing](https://globalcatalog.cloud.ibm.com/api/v1/814fb158-af9c-4d3c-a06b-c7da42392845/pricing)). Limits are 12 vCPU and 48 G per instance, a 24 h job timeout and a 600 s request timeout ([limits](https://cloud.ibm.com/docs/codeengine?topic=codeengine-limits)). Terraform `ibm_code_engine_app` exists. SLA: NOT VERIFIED.

---

### Summary table (US regions, Linux, on-demand)

Arithmetic: price per hour = vCPU × ($ per vCPU-h) + GiB × ($ per GiB-h). For Fargate x86 at 2 vCPU / 8 GB: 2 × 0.04048 + 8 × 0.004445 = $0.1165. AWS, ACI and Oracle print "GB"; Lambda's "MB" means 1,024 KB.

| Product | $/vCPU-h | $/GiB-h | 2 vCPU / 8 GiB | 4 vCPU / 8 GiB | Billed when idle / stopped | Max size; max run time | API notice | SLA | GA |
|---|---|---|---|---|---|---|---|---|---|
| Fargate x86 | 0.04048 | 0.004445 | 0.1165 | 0.1975 | Per second while running, 1-min minimum; no idle rate | 32 vCPU / 244 GB; no stated cap (retirement wait 7–14 days) | 12 mo (AWS agreement) | 99.99% multi-AZ / 99.5% per task | Nov 29, 2017 |
| Fargate Spot x86 | 0.01293 | 0.00142 | 0.0372 | 0.0631 | Same; 2-min interruption warning | Same | Same | Same | Dec 3, 2019 |
| Lambda x86 | (CPU follows memory) | 0.0600 | 0.48 (8 GB is about 4.6 vCPU) | 0.48 (same memory) | Idle not billed | 10,240 MB; 30 min | 12 mo; runtimes ≥180 days | 99.95% | Apr 9, 2015 |
| Lambda MicroVMs x86 | 0.1176 | 0.0156 | Not offered; 2 vCPU/4 GB = 0.2974 | 0.5948 | Suspended: snapshot storage only | Baseline 4 vCPU/8 GB (peak 16/32); 8 h | 12 mo | Not in Lambda SLA | Jun 22, 2026 (no label) |
| AgentCore Runtime x86 | 0.1505 | 0.0199 | 0.4602 (CPU busy all hour) | 0.7612 (size rule not verified) | Billed through idle until session ends; CPU 0 during I/O wait | 8 vCPU / 32 GB; 8 h (Instances 14 days) | 12 mo | Not verified | Oct 2025 |
| AgentCore Code Interpreter | 0.0895 | 0.00945 | 0.2546 | Not offered (max 2/8) | Idle and I/O wait free | 2 vCPU / 8 GB | 12 mo | Not verified | Oct 2025 |
| Cloud Run, instance-based | 0.0648 | 0.0072 | 0.1872 | 0.3168 | Request-based: idle free; instance-based, jobs, worker pools: whole lifecycle | 8 vCPU / 32 GiB; 60 min per request, 7 days per job task | 12 mo (excludes pre-GA) | Not verified | Nov 14, 2019 |
| ACA consumption | 0.0864 (idle 0.0108) | 0.0108 | Not offered; 2/4 = 0.216 | 0.432 (idle 0.1296) | Scale to zero free; reduced idle rate at minimum replicas | 4 vCPU / 8 GiB; no stated cap | ≥3 yr stable; preview 90 days | 99.95% | Not verified |
| ACI | 0.0405 | 0.00445 | 0.1166 | 0.1976 | Billed until group stopped; stop loses state | 31 vCPU / 240 GB; no stated cap | Same | 99.9% | Apr 25, 2018 |
| ACI Spot (preview) | 0.01215 | 0.001335 | 0.0350 | 0.0593 | Preempted any time; no notice stated | 4 vCPU / 16 GB | Preview: 90 days | Not verified | Preview |
| OCI CI E4 (A1 Arm) | 0.0125 (A1 0.01) | 0.0015 | 0.037 (A1 0.032) | 0.062 (A1 0.052) | Stop pauses billing | 128 vCPU / 1024 GB; not stated | 12 mo | Not verified | Dec 6, 2022 |
| IBM Code Engine | 0.1152 (catalog 0.1235) | 0.01188 (0.0128) | 0.325 (0.349) | 0.556 (0.596) | n/a | 12 vCPU / 48 GB; job 24 h | Not verified | Not verified | Not verified |

### Not verified

- **Cloud Run:** request-based CPU, memory and request prices; minimum-instance and worker-pool prices; billing increment; free tier for instance-based billing; SLA; which CPU/memory combinations are allowed. The pricing and SLA pages returned only their titles.
- **Oracle:** the pricing page, a "no surcharge over the shape price" statement, and the SLA (all 403). Also per-second billing specifically for Container Instances, run time, persistent volumes and state on stop.
- **IBM:** SLA, GA date, deprecation policy, CPU/memory combinations, and which of the two conflicting catalog prices is current.
- **AgentCore:** SLA, API version string, the allowed resource-configuration sizes (so the 4 vCPU / 8 GB cost is unconfirmed), and maximum Code Interpreter and Browser session length.
- **Lambda:** duration rounding for Event Functions (not printed on the page read), EFS mounting, Terraform for MicroVMs, and whether LMI and MicroVMs are covered by the Lambda SLA.
- **Fargate:** maximum ephemeral storage, and any stated start-up time.
- **Azure:** ACA GA date; ACA Sandboxes GA status (the Learn page gives none; only secondary sources say GA); ACA retirements in the last 12 months (Service Connector preview ended Mar 30, 2026, and Functions on ACA V1 is due to retire in Sep 2027, both from secondary sources only); Spot or preview exclusions in the SLA; savings-plan percentages; Azure SDK languages other than .NET; Terraform for Sandboxes and dynamic sessions.
- **Google:** whether Cloud Run is on Google's "services subject to deprecation" list (page truncated).
- **AWS:** I found no written, AWS-wide API backward-compatibility policy beyond the 12-month Customer Agreement clause.

## N15. GPU provider stability

*API, change history, SLA and company record of the GPU providers. Returned 2 December 2026.*

Every fact below comes from a page or public API I opened today. "Secondary" marks a source that is not the provider's own. Search snippets were used only to find pages, not as sources.

**Prices that changed or need correcting against your 1 December list:**
- **Hyperstack:** $2.70 is the plain "H100". H100 NVLink is $2.80 and H100 SXM is $3.84.
- **Thunder Compute:** its "Sandboxes" (short jobs) sell H100 at $2.95, alongside the $3.20 instances.
- **Vast.ai:** read from its public API, which differs from your medians. Verified hosts, on-demand, one GPU:
  - H100 SXM: only 3 offers, at $1.74, $2.34 and $4.67.
  - RTX 4090: from $0.384. The median of the 34 offers I could read was about $0.53; the list was cut off, so there are probably more.
- **Salad:** RTX 4090 runs from $0.16 to $0.44 depending on priority level.
- **Together AI:** minimum cluster is 8 GPUs, so it has no single-GPU H100.
- **CoreWeave:** the $8.07 per-GPU price applies only to its inference-platform customers. The 8-GPU HGX H100 machine is $64.56/hr.

Every other price on your list matches today's pages.

---

### A. Runpod
1. **Interface:** Public REST API, version 2, at api.runpod.io/v2. Stop, start and restart go through `POST /v2/pods/{id}/action`; delete is `DELETE /v2/pods/{id}` (https://docs.runpod.io/pods/manage-pods). "REST API v1 is deprecated and no longer available" (https://docs.runpod.io/api-reference/overview).
   - No written deprecation policy.
   - Release notes (https://docs.runpod.io/release-notes):
     - Aug 18, 2026: "REST API v1 will be retired on November 15, 2026", which is 89 days' notice. It was retired Nov 15.
     - Aug 18, 2026: "The GraphQL API will be retired in early 2027."
     - Oct 15, 2026: breaking SDK 2.0 removed CLI commands.
     - Oct 27, 2026: Terraform 2.0.0.
     - Apr 2026: "GPU prices have been reduced across a range of SKUs."
     - Sep 23, 2026: post-paid billing beta.
2. **Billing:**
   - "Pods are billed by the second for compute and storage."
   - You need "at least one hour's worth of credits" to deploy.
   - Stopping "releases the GPU", but "You'll still be charged for volume disk storage while stopped" ($0.20/GB/month while idle).
   - At a $0 balance, "Pods without a network volume are terminated" (https://docs.runpod.io/pods/pricing).
   - Serverless is "rounded up to the nearest second" (https://docs.runpod.io/serverless/pricing).
3. **Availability:** All four SKUs are listed with prices (https://www.runpod.io/pricing). Live stock needs an account: NOT VERIFIED. Restarting a stopped pod "may be allocated zero GPUs".
4. **SLA:** "Enterprise agreements include a 99.99% uptime SLA" (https://www.runpod.io/enterprise). No SLA is published for self-serve use, and Community Cloud is not mentioned.
5. **Status (https://uptime.runpod.io/):**
   - Oct 31 – Nov 5: "CA-MTL-1 and EU-SE-1 data centers unavailable", about a day each on Nov 2 and Nov 3, and about 20 hours on Nov 4.
   - Nov 16 and Nov 18: emergency maintenance across many regions, about 11 hours and 23 hours.
   - Sep 17: API errors for about 1 hour.
   - Security: no 2026 incident found.
6. **Company:** Founded 2022 ("foundingDate 2022-10-31" in the page's structured data). "$100 million growth investment … led by Summit Partners", "valued at $1.0 billion", June 24, 2026 (https://www.runpod.io/press/runpod-raises-100m-summit-partners). Private.

### B. Lambda
1. **Interface:** Public REST Cloud API at cloud.lambda.com/api/v1 (OpenAPI version 1.10.0) covering launch, restart and terminate (https://docs.lambda.com/api/cloud).
   - The only deprecation found: one path is deprecated but "not scheduled for removal".
   - No versioning policy, and no changelog found in the docs navigation (https://docs.lambda.com/).
   - Unusual in 2026: "Lambda has a new address: lambda.com". Old lambda.ai addresses now redirect (301).
2. **Billing:** "one-minute increments"; billing "ends the moment you terminate"; filesystems are billed while they exist (https://docs.lambda.com/public-cloud/billing/). There is no stop: "instances can only be launched, restarted, or terminated" (https://docs.lambda.com/public-cloud/on-demand/creating-managing-instances/).
3. **Availability:** "self-serve, first-come access" (https://lambda.com/pricing). New accounts have an instance limit. Live stock NOT VERIFIED. No RTX 4090 is offered.
4. **SLA:** None published. NOT VERIFIED.
5. **Status:** Active incident "Egress network connectivity disruption in US-South-3 region" (High severity). The page shows no incident history (https://status.lambda.com/). No 2026 security incident found.
6. **Company:** "founded … in 2012"; "raised over $1.5B in equity"; $1 billion fixed-rate financing on Oct 1, 2026; Michel Combes became CEO in May 2026 (https://lambda.com/investors). The page shows no stock listing.

### C. Hyperstack (NexGen Cloud)
1. **Interface:** REST API at https://infrahub-api.nexgencloud.com/v1, with no stated versioning or deprecation policy (https://docs.hyperstack.cloud/docs/api-reference/introduction). Release notes (https://docs.hyperstack.cloud/docs/release-notes/):
   - Sep 17, 2026: legacy Marketplace APIs "have been removed".
   - Oct 29, 2026: "The List base model pricing API has been retired".
   - Nov 12, 2026: List model choices "no longer returns `provider`".
   - Feb 19, 2026: hard reboot disabled for H100 SXM5.
2. **Billing:** "Billed per minute." A stopped VM (SHUTOFF) is "billed at full price to maintain availability". A hibernated VM keeps "partial billing for root disk and public IP" (https://www.hyperstack.cloud/gpu-pricing). The minimum payment is $5.00 (release note, Sep 17, 2026).
3. **Availability:** Live stock NOT VERIFIED. No RTX 4090 on the pricing page.
4. **SLA:** "minimum uptime of 99.5%". The addendum is dated 15 Aug 2023 and names no tier exclusions (https://www.hyperstack.cloud/slas).
5. **Status (https://status.hyperstack.cloud/):** S3 in CA1 down about 7h42m on Nov 29; NO-1 network about 3h11m on Dec 1. The history page did not render. No 2026 security incident found.
6. **Company:** UK-based. Series A of "$45 million" at a "$354 million valuation", April 8, 2025 (https://www.nexgencloud.com/news/nexgen-cloud-secures-45-million-in-series-a-funding-to-expand-sovereign-ai-infrastructure-in-europe). Founding year NOT VERIFIED.

### D. Thunder Compute
1. **Interface:** REST API at api.thundercompute.com:8443/v1 (spec version 1.0) with `POST /instances/create`. The `mode` field is "Deprecated: retained for legacy compatibility" (https://www.thundercompute.com/docs/api-reference/instances/create-instance). No deprecation policy, and the only changelog is for the sandbox SDK.
2. **Billing:**
   - Instances are "billed per minute"; sandboxes are "billed per second" (https://www.thundercompute.com/pricing).
   - Disk costs $0.219/GB/month and is "billed only while running"; snapshots cost $0.05/GB/month.
   - "Thunder does not have a native "Stop" feature". You snapshot, then delete, and "only pay for snapshot storage" (https://www.thundercompute.com/docs/guides/stopping-instances.md).
   - Rates can change "without notice" (https://www.thundercompute.com/docs/billing.md).
3. **Availability:** The public API shows a 1-GPU H100 configuration (`"h100_x1": 3.2`) (https://api.thundercompute.com:8443/v2/pricing) but no stock field. No RTX 4090.
4. **SLA:** None found.
5. **Status:** Website, API and Instances at 100% for Sep–Dec 2026 (https://status.thundercompute.com/).
6. **Company:** Founded 2022, Y Combinator Summer 2024 batch, about 10 people (https://www.ycombinator.com/companies/thunder-compute). Raised "$13 million", Aug 19, 2026 (SiliconANGLE, secondary).

### E. Vast.ai (marketplace)
1. **Interface:** REST API at "https://console.vast.ai/api/v0", with no versioning or deprecation policy and no changelog link (https://docs.vast.ai/api-reference/introduction). The August 2026 product update lists no API changes. I did not read the other monthly updates.
2. **Billing:**
   - "Per-second billing."
   - Stopping detaches the instance from its GPU, but "Stopping an instance does not avoid storage costs".
   - At zero balance with no saved card, "instances and stored data will be destroyed" (https://docs.vast.ai/documentation/reference/billing).
3. **Availability:** Public offers API (verified hosts, on-demand, one GPU), from console.vast.ai/api/v0/bundles:
   - H100 SXM: 3 offers, $1.7356 / $2.3356 / $4.6727.
   - H100 PCIe/NVL: 3 offers, $2.54 to $3.95.
   - RTX 4090: at least 34 offers from $0.384.
   - The vast.ai pricing page itself showed "No current offers" for H100 SXM.
4. **SLA:** None. The pricing page says on-demand gives "Guaranteed uptime" but cites no terms. The compliance page makes no uptime commitment (https://vast.ai/compliance).
5. **Status:** The status page did not render (placeholder values). Security: "clean security record since launch in 2018 with no major incidents" (https://vast.ai/compliance).
6. **Company:** Launched 2018. Funding NOT VERIFIED.

### F. TensorDock (marketplace)
1. **Interface:** REST API "Version 2.0" with `POST /api/v2/instances/{id}/stop`, `/start` and `DELETE /api/v2/instances/{id}` (https://dashboard.tensordock.com/api/docs/instance-management). No deprecation policy and no changelog.
2. **Billing:** "Start with just $5". Servers are deleted when the balance reaches $0 (https://www.tensordock.com/). Billing increment and the cost of a stopped VM: NOT VERIFIED.
3. **Availability:** H100 SXM5 "From $2.25/hr" and RTX 4090 "From $0.35/hr" (homepage). Live stock NOT VERIFIED.
4. **SLA:** No uptime percentage. Credits are "10x the hourly rate" of downtime for Top Hosts and "5x" for Standard Hosts, minimum $5 (https://docs.tensordock.com/legal-information/downtime-compensation.md).
5. **Status:** No status page found.
6. **Company:** Voltage Park announced "the acquisition of TensorDock" on Mar 26, 2025 (https://voltagepark.com/blog/voltage-park-acquires-tensordock-expanding-gpu-cloud-services-for-ai-and-machine-learning). Lightning AI and Voltage Park completed a merger on Jan 21, 2026 (https://www.cooley.com/news/coverage/2026/2026-01-21-lightning-ai-and-voltage-park-complete-merger).

### G. Nebius
1. **Interface:** REST and gRPC APIs plus a CLI. "Alpha versions, such as v1alpha1 … are unstable and can change"; no notice period is stated (https://docs.nebius.com/developer-tools). Changelog (https://docs.nebius.com/changelog):
   - H100 price changes from June 1 and from Oct 1, 2026.
   - A CLI command group removed with about one week's notice (Sep 1, 2026).
   - The `READ_ONLY` disk attach mode is no longer supported (breaking).
   - Free trial "suspended as of July 13, 2026".
   - Spot prices uncapped from Nov 2026.
2. **Billing:** Per second. "Computing resources of stopped VMs are not charged"; disks are charged whether or not attached (https://docs.nebius.com/compute/resources/pricing).
3. **Availability:** A 1-GPU H100 preset exists, `1gpu-16vcpu-200gb`, only in eu-north1. "availability … depends on region and project" (https://docs.nebius.com/compute/virtual-machines/types). Live stock NOT VERIFIED.
4. **SLA:** 99.50% per VM, published Oct 6, 2026, with credits of 10%, 15% and 30%. Spot VMs are not mentioned (https://docs.nebius.com/legal/sla-levels/compute).
5. **Status (https://status.nebius.com/):** Nov 23 "CDU failure led to overheating of some compute cloud hosts", about 3h14m. The page shows only recent incidents, and the other listed ones are Token Factory and similar.
6. **Company:** "listed on Nasdaq (NBIS)", headquartered in Amsterdam (https://nebius.com/about). $5.75B convertible notes closed Aug 24, 2026 (nebius.com newsroom). Founding year NOT VERIFIED.

### H. Crusoe
1. **Interface:** REST API at "https://api.cloud.crusoe.ai"; "The current version is `/v1`", with v1alpha5 still listed (https://docs.crusoe.ai/reference/api).
   - Terms of Service v1.11, effective Nov 5, 2026: "Crusoe will notify Customer at least 90 days before significantly modifying a Customer-facing Crusoe API", and gives 90 days before discontinuing a service (https://legal.crusoe.ai/).
   - 2026 updates: A100 "no longer available in us-west1a" (Apr 28); Ubuntu 22.04 images deprecated from Dec 31, 2026 (https://docs.crusoe.ai/updates/2026.md).
2. **Billing:** Per second, for time in the running state. "Stopped VMs are not charged for on-demand usage"; the OS disk is $0.08/GiB/month (https://docs.crusoe.ai/compute/virtual-machines/overview).
3. **Availability:** The only H100 type is "h100-80gb-sxm-ib.8x" (8 GPUs), so no single H100. "Certain VM types in certain regions are currently restricted."
4. **SLA:** The terms reference an SLA page, but its text did not render: NOT VERIFIED. 90 days' notice applies to "materially adverse changes to any SLAs".
5. **Status:** One incident in the two weeks shown: Nov 24, container registry and Managed Kubernetes, about 18 minutes (https://status.crusoecloud.com/).
6. **Company:** "$3.9 billion … at a $30.9 billion valuation", Sep 17, 2026 (SiliconANGLE, secondary). Private. Founded 2018 per secondary sources only.

### I. Together AI (GPU Clusters)
1. **Interface:** REST `POST /v1/compute/clusters` (spec version 2.0.0); `num_gpus` "must be multiple of 8" (https://docs.together.ai/reference/clusters-create). Changelog (https://docs.together.ai/docs/changelog):
   - Oct 22, 2026 SDK 3.0: "The `beta` paths for … GPU clusters no longer work."
   - Oct 1, 2026: dedicated-endpoint H100 price went from $3.99 to $5.49 per hour (endpoints, not clusters).
   - No written deprecation policy.
2. **Billing:**
   - "billed hourly"; "charged … regardless of whether workloads are running" (https://support.together.ai/articles/8195778076-instant-cluster-faq).
   - Clusters cannot be paused; you delete them. Storage is billed "while a cluster is running or not" (https://docs.together.ai/docs/gpu-clusters-billing).
3. **Availability:** No single-GPU option; H100 comes in "8 to 4,000 GPUs", and on-demand is "fully self-serve" (https://together.ai/gpu-clusters).
4. **SLA:** No percentage on the GPU clusters page.
5. **Status:** No GPU-cluster component on the status page (https://status.together.ai/).
6. **Company:** "founded in 2022"; "$800 million Series C … $8.3 billion valuation … led by Aramco Ventures", July 1, 2026 (TechCrunch, secondary).

### J. CoreWeave
1. **Interface:** The Kubernetes service API, v1beta1 (`/v1beta1/cks/clusters`) at api.coreweave.com, covers clusters only. Node pools are managed through the Kubernetes API (https://docs.coreweave.com/products/cks/reference/cks-api).
   - The Terms of Service can change "without notice"; "All on-demand compute usage fees are subject to change". They were last modified June 30, 2022 (https://docs.coreweave.com/policies/terms-of-service).
2. **Billing:** Increment not stated. Quotas are raised by support ticket (https://docs.coreweave.com/products/cks/clusters/quotas.md).
3. **Availability:** H100 comes only as an 8-GPU instance at $64.56/hr. The only 1-GPU instance is GH200 at $6.50 (https://www.coreweave.com/pricing).
4. **SLA:** ">= 99.9%" for instances in multiple regions and ">= 99%" for a single region (Terms of Service).
5. **Status (https://status.coreweave.com/):** US-EAST-15A cooling disruption Nov 26–27, about 14h42m, with GPU nodes unavailable. A console sign-in (SAML) incident has been open since Dec 1.
6. **Company:** Nasdaq: CRWV, listed March 2025, founded 2017 (https://investors.coreweave.com/).

### K. DigitalOcean GPU Droplets
1. **Interface:** REST API v2, "POST request to https://api.digitalocean.com/v2/droplets" (https://docs.digitalocean.com/products/droplets/how-to/gpu/create/). No general deprecation policy. The only behaviour changes in the last 12 months are in the doctl CLI v2.0.0, Oct 14, 2026 (https://docs.digitalocean.com/release-notes/api). The pricing page says "new pricing takes effect August 1, 2026".
2. **Billing:** Per second with a 5-minute minimum. Powered-off Droplets are still billed in full until destroyed (https://www.digitalocean.com/pricing/gpu-droplets).
3. **Availability:** H100 comes as 1x or 8x at $4.41 per GPU. No RTX 4090; the nearest are RTX 4000 Ada at $0.76 and RTX 6000 Ada at $1.57. Live stock NOT VERIFIED.
4. **SLA:** "99% Uptime per month" per node; last updated Oct 21, 2025 (https://www.digitalocean.com/sla/gpu-droplets).
5. **Status:** ATL1 power degradation affecting GPU performance Sep 9, about 1h38m; SFO3 error rates Nov 19 with an impact window of about 1h39m. Neither is security-related (https://status.digitalocean.com/history.rss).
6. **Company:** NYSE: DOCN (https://investors.digitalocean.com/). Founded 2012 (https://www.digitalocean.com/about).

### L. Salad (community GPUs)
1. **Interface:** REST API at https://api.salad.com/api/public, for example `POST /organizations/{org}/projects/{project}/containers`. The spec version is "0.9.0-alpha.17", with no version in the path. Start, stop and delete endpoints exist (https://docs.salad.com/llms.txt). No policy and no changelog.
2. **Billing:** Per second while running; nothing charged once stopped or preempted (https://salad.com/pricing). Credits are bought in amounts "between $5 and $10,000" and are final (https://docs.salad.com/general/explanation/billing.md).
3. **Availability:** RTX 4090 at $0.160 (Batch) up to $0.440 (High priority). No published H100 price.
4. **SLA:** None. "A 100% run-to-request ratio cannot be consistently guaranteed"; many nodes "operate on residential networks" (https://docs.salad.com/container-engine/explanation/core-concepts/service-performance.md).
5. **Status:** The status page did not render.
6. **Company:** "founded in 2018"; $3.2M round in Dec 2020 (company press release on PRWeb).

---

### Summary

| Provider | H100 $/GPU-hr | RTX 4090 $/hr | Public API (version) | Written deprecation notice | Stopped instance billed for | Single H100 launchable | SLA | Founded / ownership |
|---|---|---|---|---|---|---|---|---|
| Runpod | PCIe 2.89 Secure / 1.99 Community; SXM 4.39 / 2.69; Serverless 5.89 | 0.89 / 0.34 | Yes, REST v2 | None (v1 retired on 89 days' notice) | Volume disk $0.20/GB-mo | Listed; live stock NV | 99.99% enterprise only | 2022, private |
| Lambda | PCIe 3.79; SXM 4.89 (8x: 4.59) | none | Yes, REST v1 (1.10.0) | None found | Can't stop; filesystems billed | Listed; stock NV | None published | 2012, no listing shown |
| Hyperstack | 2.70 (NVLink 2.80, SXM 3.84; spot 2.00) | none | Yes, REST v1 | None | Stopped: full price; hibernated: disk + IP | NV | 99.5% | NexGen (UK), private |
| Thunder | 3.20 (sandbox 2.95) | none | Yes, REST v1 | None | Can't stop; snapshot $0.05/GB-mo | 1x config in API; stock NV | None | 2022, YC, private |
| Vast.ai | SXM from 1.74, median 2.34 | from 0.384, about 0.53 median | Yes, REST v0 | None | Storage | Yes, 3 verified offers | None | 2018, funding NV |
| TensorDock | from 2.25 | from 0.35 | Yes, REST v2 | None | NV | NV | Credits only, no % | Voltage Park / Lightning AI |
| Nebius | 4.50 | none | Yes, REST and gRPC (v1, alpha) | None (alpha "can change") | Disks | 1-GPU preset, eu-north1 | 99.50% per VM | Nasdaq NBIS |
| Crusoe | 4.50 | none | Yes, REST v1 | 90 days (Terms) | OS disk $0.08/GiB-mo | No, 8x only | NV | private, $30.9B valuation |
| Together AI | 3.99 (cluster) | none | Yes, REST v1 | None | Can't pause; storage billed | No, minimum 8 | None stated | 2022, private |
| CoreWeave | 64.56 per 8-GPU machine (8.07/GPU for inference customers) | none | Kubernetes API v1beta1 | None; terms change "without notice" | NV | No, 8x only | 99.9% multi-region / 99% single | 2017, Nasdaq CRWV |
| DigitalOcean | 4.41 | none | Yes, REST v2 | None found | Full price until destroyed | 1x size offered; stock NV | 99% | 2012, NYSE DOCN |
| Salad | not published | 0.16 to 0.44 | Yes, REST (spec 0.9.0-alpha) | None | Nothing | No | None | 2018, private |

NV = not verified.

### Not verified
- **Live stock:** single H100 for every provider except Vast.ai, and RTX 4090 at Runpod, TensorDock and Salad. Checking these needs an account.
- **SLA text and founding:** Crusoe's SLA text (its legal section did not render) and its founding year (secondary only). Lambda has no published SLA.
- **Unreadable pages:** status pages of Vast.ai and Salad did not render. Status history pages of Lambda and Hyperstack did not render. Lambda's third-party incident page (isdown.app) returned 403.
- **TensorDock gaps:** billing increment, cost of a stopped VM, founding year and status page.
- **Company facts:** Vast.ai funding; founding years of Nebius and Hyperstack.
- **Changelogs and access:** Lambda and Vast.ai changelogs (none found); CoreWeave's self-serve sign-up and billing increment.
- **Crusoe support article on H100 access:** returned 403.
- **Security incidents in 2026:** searched only for Runpod and Lambda (none found). Vast.ai's own page states no major incidents; DigitalOcean's incident feed shows none.

## N16. Unit prices: memory-heavy VMs and GPUs

*Memory-heavy machine prices and GPU prices with what is bundled. Returned 2 December 2026.*

Every figure below comes from a page fetched with WebFetch today. Rows marked **(derived)** are my arithmetic on figures from those pages. All of Google Cloud is from a **secondary source** (gcloud-compute.com), because Google's own pricing pages did not render.

---

### Part 1: memory-heavy CPU machines

#### DigitalOcean Droplets
Prices are from https://www.digitalocean.com/pricing/droplets. Whether vCPUs are dedicated or shared is from https://docs.digitalocean.com/products/droplets/concepts/choosing-a-plan/.

| Plan | vCPU | Memory | Disk (SSD) | Hourly | Monthly | vCPU |
|---|---|---|---|---|---|---|
| **Memory-Optimized** m-2vcpu-16gb (cheapest 2 vCPU/16 GiB) | 2 | 16 GiB | 50 GiB | $0.12500 | $84.00 | dedicated |
| **Memory-Optimized** m-4vcpu-32gb (cheapest 4 vCPU/32 GiB) | 4 | 32 GiB | 100 GiB | $0.25000 | $168.00 | dedicated |
| General Purpose g-2vcpu-8gb | 2 | 8 GiB | 25 GiB | $0.09375 | $63.00 | dedicated |
| General Purpose g-4vcpu-16gb | 4 | 16 GiB | 50 GiB | $0.18750 | $126.00 | dedicated |
| General Purpose g-8vcpu-32gb (smallest with 32 GiB) | 8 | 32 GiB | 100 GiB | $0.37500 | $252.00 | dedicated |
| CPU-Optimized c-2 | 2 | 4 GiB | 25 GiB | $0.06250 | $42.00 | dedicated |
| CPU-Optimized c-4 | 4 | 8 GiB | 50 GiB | $0.12500 | $84.00 | dedicated |
| CPU-Optimized c-8 (smallest with 16 GiB) | 8 | 16 GiB | 100 GiB | $0.25000 | $168.00 | dedicated |
| CPU-Optimized c-16 (smallest with 32 GiB) | 16 | 32 GiB | 200 GiB | $0.50000 | $336.00 | dedicated |
| Basic (for reference) | 2 | 4 GiB | 80 GiB | $0.03571 | $24.00 | shared |
| Basic (for reference) | 4 | 8 GiB | 160 GiB | $0.07143 | $48.00 | shared |

- Memory-Optimized starts at 16 GiB, and General Purpose starts at 2 vCPU / 8 GiB. So the 2 vCPU / 4 GiB and 4 vCPU / 8 GiB sizes exist only in CPU-Optimized (and Basic).
- DigitalOcean publishes no separate per-vCPU or per-GB rate.
- The page has Regular, Premium Intel and Premium AMD tabs, but only one price per size was extracted.
- Docs quote: "They allow you to minimize cost per GB of memory, while still providing dedicated vCPUs."

#### Google Compute Engine, us-central1 (SECONDARY source)
Source: gcloud-compute.com, which shows "Last Update: Sun Nov 29 02:50:50 2026 (GMT)" and says "The accuracy of the data is not guaranteed."

| Machine type | vCPU | Memory | On-demand /hr | On-demand /mo | Spot /hr |
|---|---|---|---|---|---|
| e2-highmem-2 | 2 | 16 GB | $0.0904 | $65.99 | $0.0542 |
| e2-highmem-4 | 4 | 32 GB | $0.1808 | $131.98 | $0.1085 |
| n4-highmem-2 | 2 | 16 GB | $0.119 | $86.88 | $0.0678 |
| n4-highmem-4 | 4 | 32 GB | $0.238 | $173.77 | $0.1357 |
| e2-standard-2 (used in the derivation below) | 2 | 8 GB | $0.067 | – | $0.0402 |
| n4-standard-2 (used in the derivation below) | 2 | 8 GB | $0.0907 | – | $0.0517 |

- The source states neither disk nor whether vCPUs are dedicated or shared.
- **Per-unit rates (derived)** from the standard-2 and highmem-2 rows above. These rates reproduce the highmem-4 prices to within $0.0001.

| Series | On-demand per vCPU-hr | On-demand per GB-hr | Spot per vCPU-hr | Spot per GB-hr |
|---|---|---|---|---|
| E2 | ≈ $0.0218 | ≈ $0.002925 | ≈ $0.0131 | ≈ $0.00175 |
| N4 | ≈ $0.0312 | ≈ $0.003538 | ≈ $0.0178 | ≈ $0.002013 |

- The official per-unit rates could not be read.
- The brief says custom machine types are billed at these per-unit rates. A search snippet says Google charges custom types "a consistent 5% price premium over predefined shapes". That snippet is not verified: Google's announcement page rendered only its heading.

#### Hetzner Cloud, dedicated vCPU (CCX)
Source: https://www.hetzner.com/cloud/general-purpose. Prices are in EUR, exclude VAT and include IPv4. The page shows one hourly price per plan; monthly prices differ by location.

| Plan | vCPU | RAM | Disk (NVMe) | Hourly | Monthly, HEL1 | Monthly, NBG1 | Traffic (EU) | vCPU |
|---|---|---|---|---|---|---|---|---|
| CCX13 | 2 | 8 GB | 80 GB | €0.0593 | €36.99 | €43.49 | 20 TB | dedicated |
| CCX23 | 4 | 16 GB | 160 GB | €0.1178 | €73.49 | €86.49 | 20 TB | dedicated |
| CCX33 | 8 | 32 GB | 240 GB | €0.1891 | €117.99 | €138.99 | 30 TB | dedicated |

- No CCX plan has 2 vCPU / 16 GB or 4 vCPU / 32 GB. The smallest with 16 GB is CCX23; the smallest with 32 GB is CCX33.
- Monthly prices elsewhere: US locations (ASH, HIL) €43.99 / €87.99 / €141.49; Singapore €54.49 / €108.99 / €174.99.
- The Create button for each plan read "This product is currently unavailable."
- Quote: "from /month € 36.99 per month, excl. VAT from /month" (CCX13).

#### Fly.io, Ashburn (iad)
Sources: https://fly.io/pricing.md and https://fly.io/pricing-update/ (updated pricing, effective October 1, 2026). Machines are billed by the second, but no per-second rate is published.

| Preset | vCPU | Memory | Hourly | Monthly |
|---|---|---|---|---|
| performance-2x | 2 | 4 GB | $0.0917 | $66.00 |
| performance-2x + 12 GB extra **(derived)** | 2 | 16 GB | ≈ $0.1917 | $138.00 |
| performance-4x | 4 | 8 GB | $0.1833 | $132.01 |
| performance-4x + 24 GB extra **(derived)** | 4 | 32 GB | ≈ $0.3833 | $276.01 |
| performance-8x | 8 | 16 GB | $0.3667 | $264.01 |
| performance-16x | 16 | 32 GB | $0.7334 | $528.02 |

- The derived hourly figures assume the 720-hour month implied by the $66.00 / $0.0917 pair.
- Extra memory: "Every preset takes more RAM at $6.00 per GB per month, up to 128GB." That is about $0.00833 per GB-hour (derived).
- The docs page (https://docs.fly.io/about/pricing) says the same: "Additional Machine RAM" "$6.00/GB/month".
- Other regions cost the Ashburn price times a multiplier (London is 1.135).
- No disk is included; a stopped Machine pays $0.15 per GB of rootfs.
- The page does not say whether performance vCPUs are dedicated.

---

### Part 2: GPU machines (on demand)

#### Runpod
Source: https://www.runpod.io/pricing. Secure Cloud prices come from the visible cards. Community Cloud prices appear only in the page's JSON-LD metadata. The page does not say whether a price, vCPU count or RAM figure is per GPU; the table shows them as listed.

| GPU | VRAM | Secure $/hr | Community $/hr | vCPU | System RAM |
|---|---|---|---|---|---|
| B300 | 288 GB | 10.49 | 6.94 | 32 | 251 GB |
| B200 | 180 GB | 8.99 | 5.98 | 28 | 283 GB |
| H200 | 141 GB | 5.29 | 3.59 | 24 | 276 GB |
| H100 SXM | 80 GB | 4.39 | 2.69 | 20 | 125 GB |
| H100 NVL | 94 GB | 3.19 | 2.59 | 16 | 94 GB |
| H100 PCIe | 80 GB | 2.89 | 1.99 | 16 | 188 GB |
| RTX Pro 6000 | 96 GB | 2.69 | 1.69 | 16 | 188 GB |
| A100 SXM | 80 GB | 2.19 | 1.39 | 16 | 125 GB |
| A100 PCIe | 80 GB | 2.09 | 1.19 | 8 | 117 GB |
| Pro 6000 MIG | 48 GB | 1.39 | 1.00 | 8 | 62 GB |
| RTX 5090 | 32 GB | 1.39 | 0.69 | 9 | 35 GB |
| L40S | 48 GB | 1.09 | 0.79 | 16 | 94 GB |
| RTX 6000 Ada | 48 GB | 1.09 | 0.74 | 10 | 167 GB |
| RTX 4090 | 24 GB | 0.89 | 0.34 | 6 | 41 GB |
| L40 | 48 GB | 0.82 | 0.69 | 8 | 94 GB |
| RTX A6000 | 48 GB | 0.69 | 0.33 | 9 | 50 GB |
| L4 | 24 GB | 0.69 | 0.44 | 12 | 50 GB |
| Pro 6000 MIG | 24 GB | 0.69 | 0.50 | 4 | 31 GB |
| A40 | 48 GB | 0.59 | 0.35 | 9 | 50 GB |
| RTX 3090 | 24 GB | 0.50 | 0.22 | 16 | 125 GB |
| RTX A5000 | 24 GB | 0.27 | 0.16 | 9 | 25 GB |

- Billed per second; no spot option for Pods.
- Storage: container disk $0.10/GB/mo; volume $0.10/GB/mo running and $0.20 idle.
- Quote (JSON-LD): "On-demand B300 cloud GPU rental on Runpod. Community Cloud $6.94/hr, Secure Cloud $10.49/hr."

#### Lambda
Source: https://lambda.ai/pricing, which redirects to https://lambda.com/pricing. Prices are per GPU-hour. The page lists vCPU and RAM per machine; the per-GPU columns are **derived** by dividing by the GPU count.

| GPU | VRAM | GPUs/machine | $/GPU-hr | vCPU per GPU | RAM per GPU | Disk/machine |
|---|---|---|---|---|---|---|
| B200 | 180 GB | 8 / 4 / 2 / 1 | 7.69 / 7.79 / 7.89 / 7.99 | 26 | 362.5 / 360 / 360 / 360 GiB | 22 / 11 / 5.5 / 2.75 TiB |
| H100 SXM | 80 GB | 8 / 4 / 2 / 1 | 4.59 / 4.69 / 4.79 / 4.89 | 26 | 225 GiB | 22 / 11 / 5.5 / 2.75 TiB |
| H100 PCIe | 80 GB | 1 | 3.79 | 26 | 225 GiB | 1 TiB |
| GH200 | 96 GB | 1 | 2.59 | 64 | 432 GiB | 4 TiB |
| A100 80 GB (HGX) | 80 GB | 8 only | 3.19 | 30 | 225 GiB | 19.5 TiB |
| A100 40 GB (HGX) | 40 GB | 8 only | 1.99 | 15.5 | 225 GiB | 5.8 TiB |
| A100 PCIe | 40 GB | 4 / 2 / 1 | 1.99 | 30 | 225 GiB | 1 TiB / 1 TiB / 512 GiB |
| A100 SXM | 40 GB | 1 | 1.99 | 30 | 220 GiB | 512 GiB |
| A10 | 24 GB | 1 | 1.29 | 30 | 226 GiB | 1.3 TiB |
| A6000 | 48 GB | 4 / 2 / 1 | 1.09 | 14 | 100 GiB | 1 TiB / 1 TiB / 512 GiB |
| V100 | 16 GB | 8 only | 0.79 | 11 | 56 GiB | 5.8 TiB |
| Quadro RTX 6000 | 24 GB | 1 | 0.69 | 14 | 46 GiB | 512 GiB |

- The GPU count per table was inferred from the page's 8x / 4x / 2x / 1x tabs.
- The page gives no total per hour.
- Quote: "| NVIDIA HGX B200 | 180 GB | 208 | 2900 GiB | 22 TiB SSD | $7.69 |"

#### Hyperstack
Source: https://www.hyperstack.cloud/gpu-pricing. Column headings, verbatim: "GPU MODEL", "VRAM (GB)", "Max pCPUs per GPU", "Max RAM (GB) per GPU", "Pricing Per Hour". Billed per minute. The page does not say whether the price is per GPU; the per-GPU-hour reading below is inferred (the 8× A100 NVLink configuration, $1.45, equals the per-model rate).

| GPU | VRAM | $/hr | Max pCPU per GPU | Max RAM per GPU |
|---|---|---|---|---|
| B300 | 288 GB | 10.00 | 28 | 240 GB |
| B200 | 192 GB | 7.00 | 31 | 256 GB |
| H200 SXM | 141 GB | 5.00 | 22 | 225 GB |
| H100 SXM | 80 GB | 3.84 | 24 | 240 GB |
| H100 NVLink | 80 GB | 2.80 | 31 | 180 GB |
| H100 | 80 GB | 2.70 | 28 | 180 GB |
| RTX Pro 6000 SE | 96 GB | 2.10 | 31 | 180 GB |
| A100 SXM | 80 GB | 1.75 | 24 | 120 GB |
| A100 NVLink | 80 GB | 1.45 | 31 | 240 GB |
| A100 | 80 GB | 1.40 | 28 | 120 GB |
| L40 | 48 GB | 1.00 | 28 | 120 GB |
| A6000 | 48 GB | 0.50 | 28 | 58 GB |
| A4000 | 16 GB | 0.15 | 6 | 24 GB |

- Configurations named on the page: 1× A100 (28 vCPU, 120 GB, $1.40); 8× A100 NVLink (252 vCPU, 1,920 GB, $1.45); 1× H100 (28 vCPU, 180 GB, $2.70).
- Spot prices: H100 PCIe $2.00, RTX Pro 6000 SE $1.48, A100 $1.08, L40 $0.80, A6000 $0.40.
- Quote: "VRAM (GB)288 Max pCPUs per GPU28 Max RAM (GB) per GPU240"

#### Nebius
Source: https://nebius.com/prices. Headings: "Item", "vCPUs", "RAM, GB", "Preemptible, GPU-hour *", "On-demand, GPU-hour". Prices in USD, excluding VAT. The page states no VRAM and no GPUs per instance, and does not say whether vCPU and RAM are per GPU.

| GPU | On-demand $/GPU-hr | Preemptible $/GPU-hr | vCPU | RAM |
|---|---|---|---|---|
| HGX B300 | 9.50 | from 0.99 | 24 | 346 GB |
| HGX B200 | 8.50 | from 0.99 | 20 | 224 GB |
| HGX H200 | 5.40 | from 0.79 | 16 | 200 GB |
| HGX H100 | 4.50 | from 0.79 | 16 | 200 GB |
| RTX PRO 6000 | 1.80 | from 0.79 | 24 | 218 GB |
| L40S (Intel CPU) | from 1.55 | from 0.74 (flat) | 8–40 | 32–160 GB |
| L40S (AMD CPU) | from 1.82 | from 0.90 (flat) | 16–192 | 96–1152 GB |
| GB300 / GB200 NVL72 | "Contact us" | – | 112 | 800 GB |

- Quote: "NVIDIA HGX H100 16 200 from $0.79 $4.50"

#### DigitalOcean GPU Droplets
Prices are from https://www.digitalocean.com/pricing/gpu-droplets. Machine specs are from https://docs.digitalocean.com/products/droplets/details/features/. Billed per second, with a 5-minute minimum.

| GPU | VRAM/GPU | GPUs/machine | $/GPU-hr | vCPU per GPU | RAM per GPU | Disk (boot / scratch) |
|---|---|---|---|---|---|---|
| H200 | 141 GB | 1 or 8 | 4.47 | 24 | 240 GiB | 720 GiB / 5 TiB (1×); 2,046 GiB / 40 TiB (8×) |
| H100 | 80 GB | 1 or 8 | 4.41 | 20 | 240 GiB | same as above |
| MI325X | 256 GB | 1 or 8 | 3.80 | 20 | 164 GiB (8×: 1,310 GiB total) | same as above |
| MI300X | 192 GB | 1 or 8 | 2.59 | 20 | 240 GiB | same as above |
| RTX 6000 Ada | 48 GB | 1 only | 1.57 | 8 | 64 GiB | 500 GiB / none |
| L40S | 48 GB | 1 only | 1.57 | 8 | 64 GiB | 500 GiB / none |
| RTX 4000 Ada | 20 GB | 1 only | 0.76 | 8 | 32 GiB | 500 GiB / none |

- The 8-GPU machines: H100x8 has 160 vCPU and 1,920 GiB; H200x8 has 192 vCPU and 1,920 GiB (per-GPU figures above are divided from these).
- The docs list MI325X only as "-contracted" slugs, which do not appear in the self-service sizes API.
- Quote: "$4.41/GPU/hour" (H100).

#### Koyeb
Source: https://www.koyeb.com/pricing. Every instance is 1 GPU. Multi-GPU instances (2×, 4×, 8× of A100, A100 SXM, H100 and H200) cost exactly n times the single price, with n times the vCPU, RAM and disk.

| GPU | VRAM | $/GPU-hr | vCPU | RAM | Disk |
|---|---|---|---|---|---|
| B200 | 180 GB | 5.50 | 15 | 240 GB | 320 GB |
| H200 | 141 GB | 3.00 | 15 | 240 GB | 320 GB |
| H100 | 80 GB | 2.50 | 15 | 180 GB | 320 GB |
| RTX PRO 6000 | 96 GB | 2.20 | 15 | 220 GB | 240 GB |
| A100 SXM | 80 GB | 2.15 | 15 | 180 GB | 320 GB |
| A100 | 80 GB | 1.60 | 15 | 180 GB | 320 GB |
| L40S | 48 GB | 1.20 | 15 | 64 GB | 160 GB |
| RTX A6000 | 48 GB | 0.75 | 6 | 64 GB | 160 GB |
| L4 | 24 GB | 0.70 | 6 | 32 GB | 160 GB |
| RTX 4000 SFF Ada | 20 GB | 0.50 | 6 | 44 GB | 240 GB |

- Tenstorrent N300s (1× and 4×): "Request access", no price.
- Quote: "L40S 48GB VRAM 15 64GB 160GB $1.20 /hr"

#### Thunder Compute
Source: https://www.thundercompute.com/pricing. Prices are per GPU-hour, billed per minute. Machines can have 1, 2, 4 or 8 GPUs; no separate multi-GPU prices are listed.

| GPU | VRAM | $/GPU-hr | vCPU included (max) | RAM |
|---|---|---|---|---|
| H100 SXM | 80 GB | 3.20 | 4 (16) | 32–128 GB |
| A100 80GB | 80 GB | 1.09 | 8 (16) | 64–128 GB |
| L40 | 48 GB | 0.79 | 6 (12) | 48–96 GB |
| RTX A6000 | 48 GB | 0.35 | 6 (8) | 48–64 GB |

- Billed on top: extra vCPU $0.04/vCPU-hr. RAM scales with vCPU count (8 GB per vCPU, derived); no separate RAM rate.
- Disk: $0.219/GB/mo, with the first 100 GB per GPU included.
- Quote: "H100 SXM | 80 GB | 4 included · 16 max | 32–128 GB | 100–500 GB | $3.20/hr"

#### Google Cloud, us-central1 (SECONDARY source, gcloud-compute.com, last update Nov 29 2026)
Only whole-machine prices were obtained; they appear to include the GPU (the source shows no separate GPU line). No separate per-GPU-hour price, and nothing for T4, could be obtained.

| Machine type | GPU | VRAM | GPUs | vCPU | Memory | On-demand /hr | Spot /hr |
|---|---|---|---|---|---|---|---|
| g2-standard-4 | L4 | not stated | 1 | 4 | 16 GB | $0.7068 | $0.423 |
| a2-highgpu-1g | A100 40GB | 40 GB (from the model name) | 1 | 12 | 85 GB | $3.6734 | $2.204 |
| a2-ultragpu-1g | A100 80GB | 80 GB (from the model name) | 1 | 12 | 170 GB | $5.0688 | $3.0411 |
| a3-highgpu-1g | H100 80GB | 80 GB | 1 | 26 | 234 GB | $11.0612 | $6.5876 |

- Quote (secondary): e2-highmem-4 "Standard price per hour" 0.1808, https://gcloud-compute.com/e2-highmem-4.html

---

### Not verified
- **Google Cloud official pages:** none rendered. vm-instance-pricing, all-pricing and the GPU pricing pages returned only a title; the general-purpose, accelerator-optimized and spot-vms pages exceeded the 10 MB fetch limit; the old pricelist.json returns 404. So these are all unverified:
  - the official E2 and N4 per-vCPU and per-GB rates (only derived values above);
  - the custom-machine 5% premium;
  - separate per-GPU-hour prices for T4, L4, A100 40 GB, A100 80 GB and H100, on demand and Spot (T4 entirely);
  - L4 VRAM;
  - disk and dedicated-or-shared status for all GCP machines.
- **Fly.io:** no published rows for performance-2x at 16 GB or performance-4x at 32 GB (derived only); per-second prices; the per-region table did not render; whether performance vCPUs are dedicated.
- **Hetzner:** hourly prices per location (one figure shown); the "currently unavailable" status was read as extracted text only.
- **DigitalOcean Droplets:** Premium Intel and Premium AMD prices.
- **Runpod:** whether the price, vCPU and RAM are per GPU; Community Cloud prices are from page metadata only.
- **Nebius:** VRAM, GPU count per instance, whether vCPU and RAM are per GPU.
- **Hyperstack:** whether "Pricing Per Hour" is per GPU or per machine (only inferred above); disk per GPU model; GPU count per machine for most models.
- **Thunder Compute:** prices of multi-GPU machines.
- **Lambda:** total hourly price per machine (only per-GPU prices are shown).
