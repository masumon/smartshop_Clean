# SmartShop POS - Installation Guide

## System Requirements

- Python 3.8 or higher
- 4GB RAM minimum
- 500MB free disk space
- Windows 10/11, Linux, or macOS

## Installation Steps

### 1. Install Python Dependencies

```bash
pip install -r requirements.txt
```

### 2. Initialize Database

```bash
python db.py
```

### 3. Run the Application

```bash
python main.py
```

## First-Time Setup

### Default Admin Account
- Username: `admin`
- Password: `admin123`

**Important**: Change the default password immediately after first login.

### Configuration

Edit `settings.py` to configure:
- Shop information
- Currency settings
- Tax configuration
- SMS provider
- Payment gateways

## API Server (Optional)

To run the API server for mobile/web access:

```bash
python -c "from api.api_server import run_api_server; run_api_server()"
```

## Backup Configuration

Automatic backups are enabled by default. Configure in `settings.py`:
- `AUTO_BACKUP_ENABLED`: Enable/disable auto backup
- `AUTO_BACKUP_TIME`: Backup time (24-hour format)
- `BACKUP_RETENTION_DAYS`: How long to keep backups

## Troubleshooting

### Database Issues
```bash
python tools/data_repair.py
```

### System Health Check
```bash
python tools/health_check.py
```

## Support

For technical support:
- Developer: Mumain Ahmed
- Company: ABO Enterprise
- Email: support@smartshop.com
