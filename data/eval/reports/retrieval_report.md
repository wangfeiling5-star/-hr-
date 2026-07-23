# 检索评测报告

- 数据集版本：`2026-07-06`
- 查询总数：`20`
- 开发集：`15`
- 验收集：`5`

## 总体指标

| 阶段 | Recall@20 | Precision@3 | HitRate@3 | MRR@10 | nDCG@10 | Top3 成功条数 | P95 总延迟(ms) | Reranker失败数 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Dense only | 0.8042 | 0.3500 | 0.7000 | 0.5446 | 0.5297 | 14/20 | 2568.59 | 0 |
| BM25 only | 0.4117 | 0.1167 | 0.2000 | 0.2201 | 0.2167 | 4/20 | 2568.59 | 0 |
| RRF fusion | 0.8825 | 0.3667 | 0.6500 | 0.5627 | 0.4850 | 13/20 | 2568.59 | 0 |
| Reranker | 0.8825 | 0.4333 | 0.9000 | 0.7867 | 0.6772 | 18/20 | 2568.59 | 0 |
| Reranker + business constraints | 0.8833 | 0.4667 | 0.7500 | 0.6854 | 0.5554 | 15/20 | 2568.59 | 0 |

## 分集指标

### acceptance

| 阶段 | Recall@20 | Precision@3 | HitRate@3 | MRR@10 | nDCG@10 |
|---|---:|---:|---:|---:|---:|
| Dense only | 0.9100 | 0.3333 | 0.6000 | 0.6000 | 0.6251 |
| BM25 only | 0.3800 | 0.2000 | 0.4000 | 0.2952 | 0.2788 |
| RRF fusion | 1.0000 | 0.5333 | 0.8000 | 0.7667 | 0.6164 |
| Reranker | 1.0000 | 0.4000 | 1.0000 | 1.0000 | 0.7927 |
| Reranker + business constraints | 1.0000 | 0.4000 | 0.8000 | 0.6250 | 0.5795 |

### dev

| 阶段 | Recall@20 | Precision@3 | HitRate@3 | MRR@10 | nDCG@10 |
|---|---:|---:|---:|---:|---:|
| Dense only | 0.7689 | 0.3556 | 0.7333 | 0.5262 | 0.4979 |
| BM25 only | 0.4222 | 0.0889 | 0.1333 | 0.1951 | 0.1960 |
| RRF fusion | 0.8433 | 0.3111 | 0.6000 | 0.4947 | 0.4411 |
| Reranker | 0.8433 | 0.4444 | 0.8667 | 0.7156 | 0.6387 |
| Reranker + business constraints | 0.8444 | 0.4889 | 0.7333 | 0.7056 | 0.5473 |

## 单查询 Top3 快照

### dev_01 (dev)
- 查询：找一个 5 年以上 Java 后端工程师，做过支付或订单系统，最好在深圳，本科及以上。
- 说明：验证 Java/深圳/高年限的召回。
- 延迟：retrieval=1735.8ms, reranker=832.79ms, total=2568.59ms
- reranker 状态：ok / channels={'chroma': 'ok', 'fts': 'ok'}
- Dense only: [28, 29, 14]
- BM25 only: [69, 31, 14]
- RRF fusion: [28, 29, 8]
- Reranker: [28, 31, 45]
- Reranker + business constraints: [35, 67, 49]

### dev_02 (dev)
- 查询：找一个 Java 架构师或技术经理，10 年左右经验，有团队管理和大型项目经验。
- 说明：验证高年限架构/管理型技术人。
- 延迟：retrieval=591.21ms, reranker=1395.56ms, total=1986.77ms
- reranker 状态：ok / channels={'chroma': 'ok', 'fts': 'ok'}
- Dense only: [35, 29, 28]
- BM25 only: [69, 31, 14]
- RRF fusion: [28, 29, 14]
- Reranker: [29, 21, 35]
- Reranker + business constraints: [29, 45, 9]

### dev_03 (dev)
- 查询：找一个 Android 或手机软件方向工程师，熟悉 Linux 或嵌入式，最好在深圳。
- 说明：验证 Android/手机软件方向。
- 延迟：retrieval=1158.94ms, reranker=1139.48ms, total=2298.42ms
- reranker 状态：ok / channels={'chroma': 'ok', 'fts': 'ok'}
- Dense only: [28, 4, 18]
- BM25 only: []
- RRF fusion: [28, 4, 18]
- Reranker: [4, 18, 45]
- Reranker + business constraints: [4, 67, 18]

### dev_04 (dev)
- 查询：找一个 Python 或云计算方向工程师，最好有系统架构或平台经验。
- 说明：验证 Python/云计算/平台型检索。
- 延迟：retrieval=645.59ms, reranker=842.22ms, total=1487.81ms
- reranker 状态：ok / channels={'chroma': 'ok', 'fts': 'ok'}
- Dense only: [35, 28, 29]
- BM25 only: [9, 29, 31]
- RRF fusion: [14, 9, 31]
- Reranker: [29, 31, 9]
- Reranker + business constraints: [29, 9, 14]

### dev_05 (dev)
- 查询：找一个资深 Java 工程师，熟悉 SQL 和 Linux，地点深圳或上海都可以。
- 说明：验证典型 Java + SQL + Linux 组合。
- 延迟：retrieval=630.04ms, reranker=1094.43ms, total=1724.47ms
- reranker 状态：ok / channels={'chroma': 'ok', 'fts': 'ok'}
- Dense only: [28, 35, 29]
- BM25 only: [69, 8, 28]
- RRF fusion: [28, 8, 29]
- Reranker: [28, 15, 29]
- Reranker + business constraints: [67, 16, 29]

### dev_06 (dev)
- 查询：找一个做网站建设、ASP 程序和网页制作的人，最好会 SQL Server。
- 说明：验证传统网站/ASP 方向。
- 延迟：retrieval=1800.13ms, reranker=957.9ms, total=2758.03ms
- reranker 状态：ok / channels={'chroma': 'ok', 'fts': 'ok'}
- Dense only: [46, 35, 28]
- BM25 only: [33, 8, 69]
- RRF fusion: [28, 8, 69]
- Reranker: [46, 16, 27]
- Reranker + business constraints: [16, 8, 14]

### dev_07 (dev)
- 查询：找一个测试工程师，要求会 Java、Linux 和数据库，有 2 年以上经验。
- 说明：验证测试/QA 简历的可召回性。
- 延迟：retrieval=573.76ms, reranker=969.06ms, total=1542.82ms
- reranker 状态：ok / channels={'chroma': 'ok', 'fts': 'ok'}
- Dense only: [35, 28, 29]
- BM25 only: [69, 8, 28]
- RRF fusion: [28, 29, 8]
- Reranker: [15, 28, 8]
- Reranker + business constraints: [15, 8, 29]

### dev_08 (dev)
- 查询：找一个数据库或 SQL 开发工程师，最好也懂 JavaEE。
- 说明：验证 SQL/数据库方向。
- 延迟：retrieval=555.13ms, reranker=946.64ms, total=1501.77ms
- reranker 状态：ok / channels={'chroma': 'ok', 'fts': 'ok'}
- Dense only: [35, 8, 29]
- BM25 only: [69, 8, 28]
- RRF fusion: [8, 69, 28]
- Reranker: [28, 56, 33]
- Reranker + business constraints: [29, 9, 8]

### dev_09 (dev)
- 查询：找一个 2 到 3 年经验的 JavaEE 工程师，熟悉 Spring、Hibernate，最好在上海。
- 说明：验证中级 JavaEE 场景。
- 延迟：retrieval=586.18ms, reranker=950.78ms, total=1536.96ms
- reranker 状态：ok / channels={'chroma': 'ok', 'fts': 'ok'}
- Dense only: [14, 29, 56]
- BM25 only: [69, 31, 14]
- RRF fusion: [14, 28, 31]
- Reranker: [14, 56, 31]
- Reranker + business constraints: [14, 29, 8]

### dev_10 (dev)
- 查询：找一个企业级项目经验强的技术支持或实施工程师，懂 Java 和 Linux。
- 说明：验证支持/实施类技术岗位。
- 延迟：retrieval=618.42ms, reranker=978.93ms, total=1597.35ms
- reranker 状态：ok / channels={'chroma': 'ok', 'fts': 'ok'}
- Dense only: [28, 35, 29]
- BM25 only: [69, 31, 14]
- RRF fusion: [28, 31, 14]
- Reranker: [28, 29, 15]
- Reranker + business constraints: [29, 15, 14]

### dev_11 (dev)
- 查询：找一个 HR 经理或人事主管，擅长招聘、培训和员工关系，地点北京或上海。
- 说明：验证非技术 HR 方向。
- 延迟：retrieval=590.32ms, reranker=940.72ms, total=1531.04ms
- reranker 状态：ok / channels={'chroma': 'ok', 'fts': 'ok'}
- Dense only: [20, 3, 60]
- BM25 only: []
- RRF fusion: [20, 3, 60]
- Reranker: [20, 1, 3]
- Reranker + business constraints: [20, 1, 3]

### dev_12 (dev)
- 查询：找一个做人力资源咨询、猎头或客户经理的人，最好在广州。
- 说明：验证人才服务与销售场景。
- 延迟：retrieval=598.6ms, reranker=921.94ms, total=1520.54ms
- reranker 状态：ok / channels={'chroma': 'ok', 'fts': 'ok'}
- Dense only: [26, 20, 3]
- BM25 only: []
- RRF fusion: [26, 20, 3]
- Reranker: [26, 12, 32]
- Reranker + business constraints: [60, 26, 12]

### dev_13 (dev)
- 查询：找一个应届或初级 Java 开发，懂 Linux 和数据库，北京优先。
- 说明：验证初级/应届技术岗。
- 延迟：retrieval=597.19ms, reranker=994.26ms, total=1591.45ms
- reranker 状态：ok / channels={'chroma': 'ok', 'fts': 'ok'}
- Dense only: [28, 49, 44]
- BM25 only: [69, 8, 28]
- RRF fusion: [28, 29, 8]
- Reranker: [28, 27, 15]
- Reranker + business constraints: [15, 29, 69]

### dev_14 (dev)
- 查询：找一个项目经理或团队管理型候选人，有软件开发背景，8 年以上。
- 说明：验证项目管理和技术管理混合场景。
- 延迟：retrieval=626.97ms, reranker=1195.69ms, total=1822.66ms
- reranker 状态：ok / channels={'chroma': 'ok', 'fts': 'ok'}
- Dense only: [35, 29, 33]
- BM25 only: []
- RRF fusion: [35, 29, 33]
- Reranker: [9, 29, 21]
- Reranker + business constraints: [9, 29, 60]

### dev_15 (dev)
- 查询：找一个做人力资源分析、招聘数据统计或报表相关工作的人。
- 说明：验证偏数据分析的 HR 语义检索。
- 延迟：retrieval=583.71ms, reranker=1023.76ms, total=1607.47ms
- reranker 状态：ok / channels={'chroma': 'ok', 'fts': 'ok'}
- Dense only: [20, 3, 1]
- BM25 only: [48, 37, 52]
- RRF fusion: [20, 3, 1]
- Reranker: [3, 1, 20]
- Reranker + business constraints: [3, 1, 20]

### acc_01 (acceptance)
- 查询：找一个资深 Java 后端，最好在深圳，擅长高并发或交易链路。
- 说明：固定验收集：检验 Top3 是否能命中最强 Java/深圳 候选。
- 延迟：retrieval=581.6ms, reranker=949.04ms, total=1530.64ms
- reranker 状态：ok / channels={'chroma': 'ok', 'fts': 'ok'}
- Dense only: [28, 35, 29]
- BM25 only: [69, 31, 14]
- RRF fusion: [28, 29, 31]
- Reranker: [67, 28, 31]
- Reranker + business constraints: [35, 67, 45]

### acc_02 (acceptance)
- 查询：找一个 Python 或云平台方向的技术主管，最好能兼顾架构和落地。
- 说明：固定验收集：检验 Python/云平台语义召回。
- 延迟：retrieval=607.92ms, reranker=992.74ms, total=1600.66ms
- reranker 状态：ok / channels={'chroma': 'ok', 'fts': 'ok'}
- Dense only: [35, 29, 28]
- BM25 only: [9, 29, 31]
- RRF fusion: [14, 9, 29]
- Reranker: [29, 31, 14]
- Reranker + business constraints: [29, 14, 9]

### acc_03 (acceptance)
- 查询：找一个北京的人事主管或 HRBP，要求 8 年以上经验。
- 说明：固定验收集：检验非技术岗位的稳定性。
- 延迟：retrieval=629.38ms, reranker=1120.62ms, total=1750.0ms
- reranker 状态：ok / channels={'chroma': 'ok', 'fts': 'ok'}
- Dense only: [60, 20, 3]
- BM25 only: []
- RRF fusion: [60, 20, 3]
- Reranker: [60, 51, 3]
- Reranker + business constraints: [60, 12, 47]

### acc_04 (acceptance)
- 查询：找一个会网站制作、网页页面开发和 ASP 的候选人。
- 说明：固定验收集：检验前端/网站制作类简历。
- 延迟：retrieval=580.74ms, reranker=883.76ms, total=1464.5ms
- reranker 状态：ok / channels={'chroma': 'ok', 'fts': 'ok'}
- Dense only: [46, 28, 35]
- BM25 only: []
- RRF fusion: [46, 28, 35]
- Reranker: [46, 16, 31]
- Reranker + business constraints: [16, 35, 8]

### acc_05 (acceptance)
- 查询：放宽地点和学历，找 3 个 3 年以上的 Java 候选人做补位。
- 说明：固定验收集：检验放宽条件后 Top3 的稳定输出能力。
- 延迟：retrieval=542.87ms, reranker=982.67ms, total=1525.54ms
- reranker 状态：ok / channels={'chroma': 'ok', 'fts': 'ok'}
- Dense only: [8, 44, 28]
- BM25 only: [69, 31, 14]
- RRF fusion: [8, 28, 14]
- Reranker: [23, 31, 44]
- Reranker + business constraints: [29, 14, 69]
