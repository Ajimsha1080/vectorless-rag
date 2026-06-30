# EC2 Deployment

This folder contains Linux deployment assets for Ubuntu EC2:

- `setup-ubuntu.sh` installs Python dependencies, Nginx, and `systemd` service files.
- `vectorless-rag.service` runs FastAPI with Uvicorn on `127.0.0.1:8000`.
- `nginx-vectorless-rag.conf` exposes the app on port `80`.
- `user-data.sh` is an optional bootstrap template for new EC2 instances.

## Quick Path

1. Launch Ubuntu 22.04 or 24.04 EC2.
2. Open inbound security group ports:
   - `22` for SSH
   - `80` for HTTP
   - `443` for HTTPS if you add TLS later
3. Copy or clone the project to:

```bash
/opt/vectorless-rag
```

4. Run:

```bash
cd /opt/vectorless-rag
bash deploy/ec2/setup-ubuntu.sh
```

5. Edit credentials:

```bash
sudo nano /etc/vectorless-rag.env
```

6. Start the app:

```bash
sudo systemctl enable --now vectorless-rag
```

7. Check status:

```bash
sudo systemctl status vectorless-rag
curl http://127.0.0.1:8000/health
```

8. Visit:

```text
http://YOUR_EC2_PUBLIC_IP
```

## Deploy From Windows

If you already have an Ubuntu EC2 instance and a `.pem` key:

```powershell
powershell -ExecutionPolicy Bypass -File deploy\ec2\deploy-from-windows.ps1 `
  -HostName YOUR_EC2_PUBLIC_IP `
  -KeyPath C:\path\to\your-key.pem
```

Then SSH into EC2 and add real API keys:

```bash
sudo nano /etc/vectorless-rag.env
sudo systemctl enable --now vectorless-rag
```
