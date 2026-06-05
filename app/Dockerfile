FROM python:3.11-slim

# Install system dependencies (curl and openssh-client if needed, though we run local connection)
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Install kubectl
RUN curl -LO "https://dl.k8s.io/release/v1.30.0/bin/linux/amd64/kubectl" && \
    chmod +x kubectl && \
    mv kubectl /usr/local/bin/

# Install python dependencies including Ansible
RUN pip install --no-cache-dir flask requests ansible

WORKDIR /app

# Copy python app
COPY app/app.py .
COPY app/templates/ templates/
COPY app/static/ static/

# Copy Ansible playbooks
COPY ansible/ /app/ansible/

EXPOSE 5000

CMD ["python", "app.py"]
