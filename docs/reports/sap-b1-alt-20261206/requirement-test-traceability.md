# Requirement and test traceability

Date: 2026-12-06. Obligations from the [authoritative plan](../../plans/sap-b1-database-di-api-ingestion-20261206.md); independent oracles and existing witness inventory are in the [QA strategy](qa-strategy.md). These rows are not passing receipts.

| ID | Engineering / independent QA | Required level | Status | Executed proof and gap |
| --- | --- | --- | --- | --- |
| ALT-01 | Contracts + native / QA Lead + T1/T2 | OFFLINE | NOT STARTED | No executed proof yet |
| ALT-02 | Contracts + native / QA Lead + T1/T2 | OFFLINE | NOT STARTED | No executed proof yet |
| ALT-03 | Contracts + native / QA Lead + T1/T2 | OFFLINE | NOT STARTED | No executed proof yet |
| DB-01 | Database / T1 | OFFLINE | NOT STARTED | No executed proof yet |
| DB-02 | Database / T1 | OFFLINE | NOT STARTED | No executed proof yet |
| DB-03 | Database / T1 | OFFLINE | NOT STARTED | No executed proof yet |
| DB-04 | Database / T1 | ENGINE | BLOCKED — infrastructure/authorization | No executed proof yet |
| DI-01 | DI / T2 | OFFLINE | NOT STARTED | No executed proof yet |
| DI-02 | DI / T2 | OFFLINE | NOT STARTED | No executed proof yet |
| DI-03 | DI / T2 | OFFLINE | NOT STARTED | No executed proof yet |
| DI-04 | DI / T2 | SDK | BLOCKED — infrastructure/authorization | No executed proof yet |
| CORE-01 | Native / T3 | OFFLINE | NOT STARTED | No executed proof yet |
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
