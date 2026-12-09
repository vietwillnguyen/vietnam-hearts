# Vietnam Hearts Scheduler - Docker Deployment Guide

This guide covers how to build, deploy, and run the Vietnam Hearts Scheduler application using Docker and Google Container Registry (GCR).

## Prerequisites

1. **Docker** - Install Docker Desktop or Docker Engine
2. **Google Cloud SDK** - For GCR operations
3. **Google Cloud Project** - With Container Registry enabled

## Quick Start

### 1. Setup Configuration

```bash
# Copy environment template
cp .env.template .env

# Edit .env with your actual values
nano .env

# Create secrets directory and add Google credentials
mkdir -p secrets
# Add your google_credentials.json to secrets/
```

### 2. Build and Run Locally

```bash
# Build the image
./scripts/docker.sh build

# Run the container
./scripts/docker.sh run

# Or run in background
./scripts/docker.sh run -d
```

### 3. Deploy to Google Container Registry

```bash
# Set your GCP project and image version in scripts/deploy.config (committed to repo)
# Then deploy to GCR
./scripts/docker.sh deploy v1.1.1
```

## Docker Script Commands

The `scripts/docker.sh` script provides comprehensive Docker management:

### Basic Operations

```bash
# Build image
./scripts/docker.sh build [TAG]           # Default: latest

# Run container
./scripts/docker.sh run [OPTIONS]         # See options below
./scripts/docker.sh run -p 9000          # Run on port 9000
./scripts/docker.sh run -d               # Run in background
./scripts/docker.sh run --rm             # Remove container when stopped

# Stop container
./scripts/docker.sh stop

# View logs
./scripts/docker.sh logs

# Open shell in container
./scripts/docker.sh shell
```

### GCR Operations

```bash
# Push to Google Container Registry
./scripts/docker.sh push [TAG]           # Default: latest

# Pull from Google Container Registry
./scripts/docker.sh pull [TAG]           # Default: latest

# Full deployment workflow
./scripts/docker.sh deploy [TAG]         # Build + Push
```

### Utility Commands

```bash
# Setup Docker network
./scripts/docker.sh setup

# Clean up containers and images
./scripts/docker.sh clean

# Show help
./scripts/docker.sh help
```

## Docker Compose

For local development with additional services:

```bash
# Start application only
docker-compose up

# Start with PostgreSQL database
docker-compose --profile database up

# Run in background
docker-compose up -d

# View logs
docker-compose logs -f

# Stop services
docker-compose down
```

## Configuration

### Environment Variables

The application uses environment variables for configuration. Key variables:

- `DATABASE_URL` - Database connection string
- `GOOGLE_APPLICATION_CREDENTIALS` - Path to Google service account JSON (optional; a missing or stale path is ignored with a warning and the app falls back to Application Default Credentials)
- `ENVIRONMENT` - development/production
- `PORT` - Application port (default: 8080)

### Google Cloud Setup

1. **Enable Container Registry API**:
   ```bash
   gcloud services enable containerregistry.googleapis.com
   ```

2. **Authenticate with Google Cloud**:
   ```bash
   gcloud auth login
   gcloud config set project YOUR_PROJECT_ID
   ```

3. **Configure Docker for GCR**:
   ```bash
   gcloud auth configure-docker
   ```

4. **Update deploy.config**:
   ```bash
   # Edit scripts/deploy.config
   GCP_PROJECT_ID="your-actual-project-id"
   ```

## Production Deployment

Production deploys normally happen automatically: every push to main runs `.github/workflows/deploy.yml`, which tests, builds, and deploys the immutable `sha-<short-sha>` image tag to Cloud Run.
Deploys are serialized via a concurrency group and guarded by a git-ancestry check so a stale run cannot roll production back.
The steps below are the manual fallback.

Schema changes ship as Alembic migrations: on startup against a non-sqlite `DATABASE_URL` (Postgres/Supabase), the app runs `alembic upgrade head` automatically before serving traffic, so no manual migration step is needed as part of a deploy. See [Database Migrations](../README.md#database-migrations) in the main README.

### 1. Build Production Image

```bash
# Build with version tag
./scripts/docker.sh build v1.1.1
```

### 2. Push to GCR

```bash
# Push to registry
./scripts/docker.sh push v1.1.1
```

### 3. Deploy to Cloud Run (Optional)

```bash
# Deploy to Cloud Run
gcloud run deploy vietnam-hearts \
  --image gcr.io/YOUR_PROJECT_ID/vietnam-hearts-scheduler:v1.1.1 \
  --platform managed \
  --region us-central1 \
  --allow-unauthenticated \
  --port 8080
```

## Troubleshooting

### Common Issues

1. **Permission Denied**:
   ```bash
   chmod +x scripts/docker.sh
   ```

2. **Google Cloud Not Configured**:
   ```bash
   gcloud auth login
   gcloud config set project YOUR_PROJECT_ID
   ```

3. **Container Won't Start**:
   ```bash
   # Check logs
   ./scripts/docker.sh logs
   
   # Check environment file
   ls -la .env
   ```

4. **Port Already in Use**:
   ```bash
   # Use different port
   ./scripts/docker.sh run -p 9000
   ```

### Health Checks

The application includes health checks:

```bash
# Check container health
docker ps

# Manual health check
curl http://localhost:8080/health
```

## Security Considerations

1. **Never commit secrets** - Use `.env` files and volume mounts
2. **Use non-root user** - Container runs as `app` user
3. **Limit container resources** - Set memory and CPU limits in production
4. **Regular updates** - Keep base images updated

## Monitoring

### Logs

```bash
# View application logs
./scripts/docker.sh logs

# Follow logs in real-time
docker logs -f vietnam-hearts-container
```

### Metrics

The application exposes health endpoints:
- `/health` - Basic health check
- `/docs` - API documentation (development only)

## Backup and Recovery

### Database Backup

```bash
# If using PostgreSQL with docker-compose
docker exec vietnam-hearts-postgres pg_dump -U vietnam_hearts vietnam_hearts > backup.sql
```

### Configuration Backup

```bash
# Backup environment configuration
cp .env .env.backup
cp -r secrets/ secrets.backup/
```

## Support

For issues related to:
- **Docker**: Check Docker documentation
- **Google Cloud**: Check GCP documentation
- **Application**: Check the main README.md

## Configuration

All non-secret deployment settings (project IDs, regions, image name, version) are stored in
`scripts/deploy.config`. Edit that file to change deployment targets — do not
edit `scripts/docker.sh` directly.

```bash
# Key settings in deploy.config:
GCP_PROJECT_ID    # GCP project for container registry
IMAGE_NAME        # Docker image name
IMAGE_VERSION     # Human-friendly version tag (bump on each release; CI deploys the per-commit sha tag)
GCR_REGION        # Registry region
CLOUD_RUN_REGION  # Cloud Run deployment region
```

## Version History

- **v3.0.5** - Config-driven deployment via deploy.config
- **v3.0.4** - Codebase simplification refactor
- **v1.1.1** - Docker support added 