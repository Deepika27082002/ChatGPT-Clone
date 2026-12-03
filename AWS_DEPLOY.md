# Deploying to AWS

This repository is set up for both AWS deployment paths:

1. **Docker + Amazon ECR + AWS App Runner** (managed container, automatic HTTPS)
2. **Amazon EC2** (Ubuntu VM with persistent local SQLite/Chroma disk storage)

---

## Method 1: Docker + Amazon ECR + AWS App Runner

Best if you want automatic HTTPS (required by browsers for microphone voice input) and a managed container workflow.

### 1. Create an ECR repository

In the AWS Console (or AWS CLI), create a private ECR repository named `chatgpt-clone` in your preferred region (for example, `us-east-1`):

```bash
aws ecr create-repository --repository-name chatgpt-clone --region us-east-1
```

### 2. Build and push the Docker image

Replace `<ACCOUNT_ID>` and `<REGION>`:

```bash
aws ecr get-login-password --region <REGION> \
  | docker login --username AWS --password-stdin <ACCOUNT_ID>.dkr.ecr.<REGION>.amazonaws.com

# Use --platform linux/amd64 if building from an Apple Silicon Mac
docker build --platform linux/amd64 -t chatgpt-clone .

docker tag chatgpt-clone:latest <ACCOUNT_ID>.dkr.ecr.<REGION>.amazonaws.com/chatgpt-clone:latest
docker push <ACCOUNT_ID>.dkr.ecr.<REGION>.amazonaws.com/chatgpt-clone:latest
```

### 3. Create the App Runner service

1. Open **AWS App Runner** → **Create service**.
2. Source: **Container registry** → **Amazon ECR** → pick `chatgpt-clone:latest`.
3. Deployment trigger: **Manual** (or **Automatic** on ECR push).
4. Configure service:
   - **Port:** `8501`
   - **CPU / Memory:** `1 vCPU` / `2 GB` (recommended for ChromaDB)
   - **Environment variables:** Add your keys from `.env.example` (`GOOGLE_API_KEY`, `TAVILY_API_KEY`, `LANGSMITH_TRACING`, `LANGSMITH_ENDPOINT`, `LANGSMITH_API_KEY`, `LANGSMITH_PROJECT`).
5. Click **Create & deploy** and open the generated `https://...awsapprunner.com` URL.

> **Note:** App Runner containers use ephemeral local storage, so `data/`, `uploads/`, and `chroma_db/` reset on redeploy unless connected to an external database.

---

## Method 2: Amazon EC2 (Ubuntu + systemd + Nginx)

Best if you want your local SQLite threads (`data/`) and Chroma vectors (`chroma_db/`) to persist on the instance disk.

### 1. Launch an EC2 instance

1. Choose **Ubuntu Server 24.04 LTS** (`t3.small` recommended; `t3.micro` works with the 2 GB swap file created by the setup script).
2. Security Group inbound rules:
   - **SSH (22)** from your IP
   - **HTTP (80)** from `0.0.0.0/0`
   - **HTTPS (443)** from `0.0.0.0/0` (needed if adding SSL for browser mic access)

### 2. Clone and run setup on the EC2 instance

```bash
ssh -i your-key.pem ubuntu@<EC2_PUBLIC_IP>

git clone https://github.com/Deepika27082002/ChatGPT-Clone.git
cd ChatGPT-Clone
chmod +x deploy/ec2_setup.sh
./deploy/ec2_setup.sh
```

### 3. Add API keys and start the service

Edit `.env` with your keys:

```bash
nano .env
```

Enable and start the `systemd` service:

```bash
sudo cp deploy/chatgpt-clone.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now chatgpt-clone
sudo systemctl status chatgpt-clone
```

### 4. Configure Nginx reverse proxy

```bash
sudo cp deploy/nginx.conf /etc/nginx/sites-available/chatgpt-clone
sudo ln -sf /etc/nginx/sites-available/chatgpt-clone /etc/nginx/sites-enabled/chatgpt-clone
sudo rm -f /etc/nginx/sites-enabled/default
sudo nginx -t
sudo systemctl restart nginx
```

Your app is now reachable at `http://<EC2_PUBLIC_IP>`.

### 5. Enable HTTPS for voice input (recommended)

Browsers require **HTTPS** (outside `localhost`) for microphone recording. If you point a domain name at your EC2 public IP:

1. Update `server_name _;` in `/etc/nginx/sites-available/chatgpt-clone` to `server_name yourdomain.com;`.
2. Install Certbot and issue a free TLS certificate:
   ```bash
   sudo apt-get install -y certbot python3-certbot-nginx
   sudo certbot --nginx -d yourdomain.com
   ```
