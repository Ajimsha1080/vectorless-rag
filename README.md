# Vectorless RAG

Production-ready starter app for a PageIndex + Groq vectorless RAG workflow. The app lets a user upload a PDF, ask questions against the document tree, inspect selected sections, and get a cited answer.

## What This Project Is

This is an LLM-powered RAG system, not a full autonomous agent. It follows a controlled pipeline:

1. Upload a PDF to PageIndex.
2. Fetch the PageIndex document tree.
3. Ask an LLM to select relevant `node_id`s from the tree.
4. Retrieve those sections.
5. Generate a grounded answer with section and page citations.

## Project Structure

```text
.
+-- app/
|   +-- config.py        # Environment settings
|   +-- rag.py           # PageIndex + Groq RAG service
|   +-- server.py        # FastAPI app and API routes
+-- static/
|   +-- index.html       # Production UI
|   +-- styles.css
|   +-- app.js
+-- deploy/
|   +-- ec2/             # EC2 systemd and Nginx deployment files
+-- pdf/
|   +-- NLP.pdf          # Sample document
+-- vectorlessrage.ipynb # Original experiment notebook
+-- Dockerfile
+-- main.py
+-- requirement.txt
+-- pyproject.toml
```

## Requirements

- Python 3.10+
- PageIndex API key
- Groq API key

## Local Setup

Create and activate a virtual environment:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

Install dependencies:

```powershell
pip install -r requirement.txt
```

Create your local environment file:

```powershell
Copy-Item .env.example .env
```

Then edit `.env`:

```env
PAGEINDEX_API_KEY=your_pageindex_api_key
GROQ_API_KEY=your_groq_api_key
GROQ_MODEL=openai/gpt-oss-120b
UPLOAD_DIR=uploads
```

Run the app:

```powershell
python main.py
```

Open:

```text
http://127.0.0.1:8000
```

## API

Health check:

```http
GET /health
```

Upload a PDF:

```http
POST /api/documents
Content-Type: multipart/form-data

file=<PDF>
```

Ask a question:

```http
POST /api/ask
Content-Type: application/json

{
  "doc_id": "your_pageindex_doc_id",
  "query": "What syllabus is covered in NLP?"
}
```

Fetch a document tree:

```http
GET /api/documents/{doc_id}/tree
```

## Docker

Build:

```powershell
docker build -t vectorless-rag .
```

Run:

```powershell
docker run --env-file .env -p 8000:8000 vectorless-rag
```

## AWS App Runner Deployment

The simplest production path is AWS App Runner with a container image in Amazon ECR.

### 1. Build and Push to ECR

Set variables:

```powershell
$AWS_REGION="us-east-1"
$ACCOUNT_ID="your_aws_account_id"
$REPOSITORY="vectorless-rag"
```

Create the repository:

```powershell
aws ecr create-repository --repository-name $REPOSITORY --region $AWS_REGION
```

Authenticate Docker:

```powershell
aws ecr get-login-password --region $AWS_REGION | docker login --username AWS --password-stdin "$ACCOUNT_ID.dkr.ecr.$AWS_REGION.amazonaws.com"
```

Build and push:

```powershell
docker build -t $REPOSITORY .
docker tag "$REPOSITORY`:latest" "$ACCOUNT_ID.dkr.ecr.$AWS_REGION.amazonaws.com/$REPOSITORY`:latest"
docker push "$ACCOUNT_ID.dkr.ecr.$AWS_REGION.amazonaws.com/$REPOSITORY`:latest"
```

### 2. Create an App Runner Service

In AWS Console:

1. Open **App Runner**.
2. Create service.
3. Select **Container registry**.
4. Choose the ECR image you pushed.
5. Set port to `8000`.
6. Add environment variables:
   - `PAGEINDEX_API_KEY`
   - `GROQ_API_KEY`
   - `GROQ_MODEL`
   - `UPLOAD_DIR=uploads`
7. Deploy.

Use `/health` as the health endpoint.

### Production Notes

- Store API keys in AWS Secrets Manager or App Runner environment variables.
- App Runner storage is ephemeral. For long-term uploaded file storage, use S3 and pass files to PageIndex from a temporary local path.
- Add authentication before exposing private documents publicly.
- Restrict CORS origins in `app/server.py` before serving a real production domain.
- Add observability with CloudWatch logs and alarms.

## Original Notebook

The original experiment remains in `vectorlessrage.ipynb`. Use it for exploration; use the FastAPI app for local testing and deployment.

## AWS EC2 Deployment

Use this path when you want your own EC2 virtual machine with Nginx and `systemd`.

### 1. Launch EC2

Recommended starting point:

- AMI: Ubuntu Server 22.04 LTS or 24.04 LTS
- Instance: `t3.micro` for testing, `t3.small` or larger for production
- Storage: 16 GB or more
- Security group inbound rules:
  - SSH `22` from your IP
  - HTTP `80` from anywhere
  - HTTPS `443` from anywhere if you add TLS

### 2. Copy Project to EC2

From your local machine, either push this project to GitHub and clone it on EC2, or copy the folder with `scp`.

From Windows, you can use the included helper after creating an Ubuntu EC2 instance:

```powershell
powershell -ExecutionPolicy Bypass -File deploy\ec2\deploy-from-windows.ps1 `
  -HostName YOUR_EC2_PUBLIC_IP `
  -KeyPath C:\path\to\your-key.pem
```

On EC2, place it here:

```bash
sudo mkdir -p /opt/vectorless-rag
sudo chown -R ubuntu:www-data /opt/vectorless-rag
```

Then from inside the project:

```bash
cd /opt/vectorless-rag
bash deploy/ec2/setup-ubuntu.sh
```

### 3. Add API Keys

Edit the server environment file:

```bash
sudo nano /etc/vectorless-rag.env
```

Set:

```env
PAGEINDEX_API_KEY=your_pageindex_api_key
GROQ_API_KEY=your_groq_api_key
GROQ_MODEL=openai/gpt-oss-120b
UPLOAD_DIR=/opt/vectorless-rag/uploads
```

### 4. Start Service

```bash
sudo systemctl enable --now vectorless-rag
sudo systemctl status vectorless-rag
```

Check locally on EC2:

```bash
curl http://127.0.0.1:8000/health
```

Open in browser:

```text
http://YOUR_EC2_PUBLIC_IP
```

### 5. View Logs

```bash
sudo journalctl -u vectorless-rag -f
sudo tail -f /var/log/nginx/access.log
sudo tail -f /var/log/nginx/error.log
```

### 6. Restart After Updates

```bash
cd /opt/vectorless-rag
git pull
.venv/bin/pip install -r requirement.txt
sudo systemctl restart vectorless-rag
```

### Optional HTTPS

After pointing a domain name to the EC2 public IP, install Certbot:

```bash
sudo apt-get install -y certbot python3-certbot-nginx
sudo certbot --nginx -d your-domain.com
```
