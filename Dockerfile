FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --create-home app
COPY data data
COPY reports/agent.json reports/agent.json
COPY tracebench tracebench
COPY samples samples
COPY static static
ENV TRACE_HOME=/home/app/.local
USER app
EXPOSE 8710
CMD ["python","-m","tracebench","--docker"]
