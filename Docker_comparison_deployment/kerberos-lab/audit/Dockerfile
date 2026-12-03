FROM python:3.12-slim
RUN python -m pip install --no-cache-dir 'impacket>=0.12,<0.15'
WORKDIR /work
COPY get_tgs_hash.py fix_asrep_aes.py /opt/audit/
CMD ["bash"]
