# Requirement and test traceability

Date: 2026-12-06. Obligations from the [authoritative plan](../../plans/sap-b1-database-di-api-ingestion-20261206.md); independent oracles and existing witness inventory are in the [QA strategy](qa-strategy.md). Partial results below are bounded by their named proof; unexecuted rows remain obligations.

| ID | Engineering / independent QA | Required level | Status | Executed proof and gap |
| --- | --- | --- | --- | --- |
| ALT-01 | Contracts + native / QA Lead + T1/T2 | OFFLINE | ACCEPTED | A0 contract/native and independent QA; [review](qa-a0-review.md), [Tester 1](tester1-a0.md) |
| ALT-02 | Contracts + native / QA Lead + T1/T2/T3 | OFFLINE | IN PROGRESS | Prior A0 raw/native binding passed; later canonical broad-grant profile/resource finding reopens final acceptance; A3 repair/independent denial + correction required |
| ALT-03 | Contracts + native / QA Lead + T1/T2/T3 | OFFLINE | IN PROGRESS | A0 codec/cold replay passed; alternate canonical strict typed-content check pending A3 repair and independent QA |
| DB-01 | Database / T1 | OFFLINE | IN PROGRESS | [32 independent reader cases](tester1-reader.md), [Lead review](qa-reader-review.md); SQL native pass separately; final native fault QA pending |
| DB-02 | Database / T1 | OFFLINE | IN PROGRESS | [32 independent reader cases](tester1-reader.md), [Lead review](qa-reader-review.md); SQL native pass separately; final native fault QA pending |
| DB-03 | Database / T1 | OFFLINE | IN PROGRESS | [32 independent reader cases](tester1-reader.md), [Lead review](qa-reader-review.md); SQL native pass separately; final native fault QA pending |
| DB-04 | Database / T1 | ENGINE | BLOCKED — infrastructure/authorization | No executed proof yet |
| DI-01 | DI / T2 | OFFLINE | IN PROGRESS | Compiled fake helper under master security repair; independent QA pending |
| DI-02 | DI / T2 | OFFLINE | IN PROGRESS | Compiled fake helper under master security repair; independent QA pending |
| DI-03 | DI / T2 | OFFLINE | IN PROGRESS | Compiled fake helper under master security repair; independent QA pending |
| DI-04 | DI / T2 | SDK | BLOCKED — infrastructure/authorization | No executed proof yet |
| CORE-01 | Native / T3 | OFFLINE | IN PROGRESS | [SQL](sql-items-native-receipt.json) and [DI](di-items-native-receipt.json) native paths passed, 32 ordinary app reads each; independent shared QA pending |
| CORE-02 | Native / T3 | OFFLINE | NOT STARTED | No executed proof yet |
| CORE-03 | Native / T3 | OFFLINE | NOT STARTED | No executed proof yet |
| CORE-04 | Native / T3 | OFFLINE | NOT STARTED | No executed proof yet |
| CORE-05 | Native / T3 | OFFLINE | NOT STARTED | No executed proof yet |
| MAP-01 | Mapping / T3 | OFFLINE | NOT STARTED | No executed proof yet |
| MAP-02 | Mapping / T3 | OFFLINE | NOT STARTED | No executed proof yet |
| MAP-03 | Mapping / T3 | OFFLINE | NOT STARTED | No executed proof yet |
| OPS-01 | Runtime / T3 | OFFLINE | NOT STARTED | No executed proof yet |
| OPS-02 | Runtime / T3 | OFFLINE | NOT STARTED — conditional topology not selected | No executed proof yet |
| OPS-03 | Runtime / T3 | OFFLINE | NOT STARTED | No executed proof yet |
| REAL-01 | Master + SAP owner / QA Lead | REAL | BLOCKED — infrastructure/authorization | No executed proof yet |
| REAL-02 | Master + SAP owner / QA Lead | REAL | BLOCKED — infrastructure/authorization | No executed proof yet |
| REAL-03 | Master + SAP owner / QA Lead | REAL | BLOCKED — infrastructure/authorization | No executed proof yet |

A shared ID needs both database and DI paths where applicable. Partial component proof does not close native app, actual engine, SDK or REAL obligations. Every successor records exact test nodes, source/runtime/environment pins, fault/correction results and remaining gaps.
