# Jagadamba WhatsApp intake

This gateway accepts voice notes, PDFs and invoice photos from an approved sender roster. The packaged gateway and Python worker enforce intake-only mode. Finance reviews and links readings to accepted ERP invoices in the signed web app.

Use `.env.example` as a template for a private deployment file. Populate the tenant, installation, sender and reviewer identities. Provision PostgreSQL, Kafka and private S3-compatible storage. For a disposable local environment, use the infrastructure example at `deploy/local/ingestion/.env.example` and the service definitions in `deploy/local/ingestion/compose.yaml`.

With the same private environment loaded, apply the migrations with `python scripts/setup_local_whatsapp_gateway.py`. Start the Python worker with `python -m scripts.run_whatsapp_gateway_core` from the installed Python environment with the ingestion and media extras. Build the gateway from the locked Node dependencies under `services/whatsapp-gateway` and start `node dist/index.js` inside that directory. The signed web app and ERP workflow can run before the gateway starts.

Configure the Finance operator in the team roster with invoice read access and `invoice_review` enabled. Grant the reviewed invoice-media, report and verification tools for the accepted ERP and internal report workspaces. Preserve the custody key in the operator's secret store and use a separately approved WhatsApp number for pairing.

For a pilot where one Finance-reviewed invoice photo or PDF suffices, set the Finance operator's `invoice_review_evidence` to `reviewed_document`. The default `document_and_voice` requires both a reviewed document and a reviewed voice note. A reviewer must link the original to the selected invoice. ERP postings supply the receiving balance in either mode.
