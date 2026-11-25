FROM python@sha256:a630a63cdb314e2d138a2fca3e375e319e8568346ffafac5b980f888630ac4f1
WORKDIR /app
COPY deploy/local/erp-core/edge/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt
COPY src/fyralis/foundation /app/fyralis/foundation
COPY src/fyralis/connectors/erp_synthetic/assignment.py src/fyralis/connectors/erp_synthetic/types.py src/fyralis/connectors/erp_synthetic/synthetic.py src/fyralis/connectors/erp_synthetic/spool.py src/fyralis/connectors/erp_synthetic/edge.py /app/fyralis/connectors/erp_synthetic/
RUN touch /app/fyralis/__init__.py /app/fyralis/connectors/__init__.py /app/fyralis/connectors/erp_synthetic/__init__.py
COPY deploy/local/erp-core/edge/entrypoint.py /app/entrypoint.py
RUN python -c 'import hashlib,json,pathlib; root=pathlib.Path("/app"); paths=sorted(root.glob("fyralis/**/*.py")); (root/"source-hashes.json").write_text(json.dumps({str(p.relative_to(root)):hashlib.sha256(p.read_bytes()).hexdigest() for p in paths},sort_keys=True,indent=2)+"\n")'
USER 65532:65532
ENTRYPOINT ["python", "/app/entrypoint.py"]
