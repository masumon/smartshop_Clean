# 🚀 SmartShop POS - Deployment & Launch Guide

## QUICK START

### Desktop Application
```bash
# Run desktop app directly
python desktop_app.py

# Or through integration
python APP_INTEGRATION.py
# Then select option 1
```

### Web Dashboard
```bash
# Run Flask server
python main_gcp.py

# Open browser
# http://localhost:5000
```

### Complete System
```bash
python APP_INTEGRATION.py
# Select option 4 to run all components
```

---

## SYSTEM REQUIREMENTS

**Minimum Requirements:**
- Python 3.10+
- 2GB RAM
- 500MB disk space
- Windows 10+ / Linux / macOS

**Recommended:**
- Python 3.11+
- 4GB RAM
- 1GB disk space
- Modern web browser

---

## INSTALLATION

### Step 1: Install Dependencies
```bash
pip install -r requirements.txt
```

### Step 2: Initialize Database
```bash
python -c "from security import SettingsDB; db = SettingsDB(); print('✅ Database initialized')"
```

### Step 3: Verify Security
```bash
python -c "from security import verify_no_tampering; result = verify_no_tampering(); print('✅ Security verified:', result['developer_name'])"
```

### Step 4: Test Components
```bash
python APP_INTEGRATION.py
# Verify all components show "ready" status
```

---

## PRODUCTION DEPLOYMENT

### For Heroku (Free Cloud)

1. **Create Heroku Account**
   - Visit https://www.heroku.com
   - Sign up for free account

2. **Install Heroku CLI**
   ```bash
   # Windows
   Download from: https://devcenter.heroku.com/articles/heroku-cli

   # Linux/Mac
   brew tap heroku/brew && brew install heroku
   ```

3. **Login to Heroku**
   ```bash
   heroku login
   ```

4. **Create Application**
   ```bash
   heroku create smartshop-pos-[unique-id]
   ```

5. **Deploy**
   ```bash
   git push heroku main
   ```

6. **Open Application**
   ```bash
   heroku open
   ```

**Live URL:** https://smartshop-pos-app-1b5d8488ae7e.herokuapp.com

### For Local Server

1. **Configure Server**
   ```python
   # In main_gcp.py or APP_INTEGRATION.py
   API_HOST = "0.0.0.0"  # Listen on all interfaces
   API_PORT = 5000
   DEBUG_MODE = False    # For production
   ```

2. **Use Production WSGI Server**
   ```bash
   pip install gunicorn
   gunicorn -w 4 -b 0.0.0.0:5000 main_gcp:app
   ```

3. **Setup SSL Certificate**
   - Use Let's Encrypt for free SSL
   - Configure nginx as reverse proxy

### For Docker

1. **Create Dockerfile**
   ```dockerfile
   FROM python:3.11-slim
   WORKDIR /app
   COPY requirements.txt .
   RUN pip install -r requirements.txt
   COPY . .
   CMD ["python", "main_gcp.py"]
   ```

2. **Build and Run**
   ```bash
   docker build -t smartshop-pos .
   docker run -p 5000:5000 smartshop-pos
   ```

---

## CONFIGURATION

### Environment Variables

Create `.env` file:
```env
# Application
DEBUG_MODE=False
ENVIRONMENT=production
LOG_LEVEL=INFO

# Database
DATABASE_PATH=database/smartshop.db
DATABASE_BACKUP_PATH=database/backups
DATABASE_ENABLE_WAL=True

# Security
API_SECRET_KEY=your-secret-key-here
JWT_SECRET_KEY=your-jwt-secret-here
JWT_EXPIRATION_HOURS=24
BCRYPT_ROUNDS=12

# API
API_HOST=0.0.0.0
API_PORT=5000
API_CORS_ORIGINS=http://localhost:3000,https://yourapp.com
API_RATE_LIMIT=100

# Payment Gateway
BKASH_ENABLED=False
NAGAD_ENABLED=False
ROCKET_ENABLED=False
STRIPE_ENABLED=False

# Cloud Sync
CLOUD_SYNC_ENABLED=False

# Backup
BACKUP_ENABLED=True
BACKUP_FREQUENCY=daily
BACKUP_RETENTION_DAYS=30

# UI
UI_THEME=professional
UI_LANGUAGE=bn
```

### Database Configuration

**Default Location:** `database/smartshop.db`

**Backup Location:** `database/backups/`

**Settings Database:** `database/settings.db`

---

## OPERATIONS

### Database Backup

**Manual Backup:**
```python
from backup_module import auto_backup
auto_backup.backup_database()
print("✅ Backup created")
```

**Scheduled Backup:**
- Automatically runs daily at 2:00 AM
- Retention: 30 days by default
- Location: `database/backups/`

### User Management

**Create User:**
```python
from auth import create_user
create_user("username", "email@example.com", "password", role="staff")
```

**Reset Password:**
```python
from auth import reset_password
reset_password("username", "new_password")
```

### Monitoring

**Check Application Status:**
```bash
curl http://localhost:5000/health
# Returns: {"status": "healthy"}
```

**View API Docs:**
```
http://localhost:5000/api/docs
```

**Check Logs:**
```bash
tail -f logs/app.log
```

---

## TROUBLESHOOTING

### Issue: "ModuleNotFoundError"
**Solution:** Install missing modules
```bash
pip install -r requirements.txt
```

### Issue: "Address already in use"
**Solution:** Change port or kill process
```bash
# Change port in .env
API_PORT=8000

# Or kill existing process
lsof -ti:5000 | xargs kill -9
```

### Issue: "Database locked"
**Solution:** Restart application
```bash
# Kill Python process
pkill -f python

# Restart
python APP_INTEGRATION.py
```

### Issue: "Permission denied"
**Solution:** Check user permissions
```bash
# Unix/Linux/Mac
chmod -R 755 database/
chmod -R 755 logs/
```

### Issue: "CORS errors"
**Solution:** Update CORS origins
```python
# In settings.py
API_CORS_ORIGINS = [
    "http://localhost:3000",
    "https://yourapp.com"
]
```

---

## SECURITY CHECKLIST

Before production deployment:

- [ ] Change default admin password
- [ ] Set API_SECRET_KEY to random value
- [ ] Set JWT_SECRET_KEY to random value
- [ ] Disable DEBUG_MODE
- [ ] Setup SSL certificate
- [ ] Configure firewall rules
- [ ] Setup automated backups
- [ ] Enable two-factor authentication
- [ ] Review audit logs
- [ ] Test disaster recovery

### Generate Secure Keys

```python
import secrets
print("API Key:", secrets.token_urlsafe(32))
print("JWT Key:", secrets.token_urlsafe(32))
```

---

## PERFORMANCE OPTIMIZATION

### Database Optimization
```python
# Enable WAL mode (Write-Ahead Logging)
DATABASE_ENABLE_WAL=True

# Increase cache size
PRAGMA cache_size = 10000

# Regular vacuum
VACUUM
```

### API Optimization
```python
# Enable response caching
API_CACHE_ENABLED=True
API_CACHE_TTL=300

# Gzip compression
GZIP_ENABLED=True

# Rate limiting
API_RATE_LIMIT=100
```

### Frontend Optimization
```html
<!-- Minify CSS/JS in production -->
<!-- Use CDN for static files -->
<!-- Enable browser caching -->
```

---

## MONITORING & MAINTENANCE

### Daily Tasks
- Check error logs
- Monitor disk space
- Verify backups completed
- Review API response times

### Weekly Tasks
- Review security audit logs
- Check system performance metrics
- Test backup restoration
- Review user access patterns

### Monthly Tasks
- Database optimization (VACUUM)
- Performance analysis
- Security updates
- Feature feedback review

### Quarterly Tasks
- Full system audit
- Disaster recovery drill
- Capacity planning
- Technology stack review

---

## SUPPORT & UPDATES

### Getting Help
**Developer:** Mumain Ahmed Sumon
**Email:** m.a.sumon92@gmail.com
**Phone:** +880-1825-007977

### Version Updates

Check for updates:
```bash
# Check current version
python -c "from APP_INTEGRATION import AppConfig; print(AppConfig.APP_VERSION)"
```

Update process:
1. Backup database
2. Pull latest code
3. Run migrations
4. Restart application
5. Verify functionality

### Bug Reporting

Include:
- SmartShop POS version
- Python version
- Error message
- Steps to reproduce
- Screenshots/logs

---

## ADDITIONAL RESOURCES

- **API Documentation:** `/api/docs`
- **Database Schema:** See `database/schema.sql`
- **Configuration Guide:** `.env` file
- **Security Guide:** `security/` module
- **Architecture:** `ENTERPRISE_BUILD_COMPLETE.md`

---

## DEPLOYMENT CHECKLIST

**Pre-Deployment:**
- [ ] All tests passing
- [ ] Code reviewed
- [ ] Dependencies updated
- [ ] Environment configured
- [ ] Backups ready

**Deployment:**
- [ ] Database migrated
- [ ] Security verified
- [ ] API endpoints tested
- [ ] Web dashboard loaded
- [ ] User access configured

**Post-Deployment:**
- [ ] Monitor error logs
- [ ] Verify all features
- [ ] Test user workflows
- [ ] Monitor performance
- [ ] Document issues

---

## SUCCESS CONFIRMATION

Your SmartShop POS system is ready when:

✅ Desktop app launches without errors
✅ Web dashboard displays KPI cards with data
✅ API responds to requests at `/api/docs`
✅ Database is initialized and populated
✅ Developer credit is locked and immutable
✅ Business settings are editable
✅ User authentication works
✅ All 11 screens are accessible
✅ Backups are automated
✅ Logs are being recorded

**If all checkmarks are green, you're good to go! 🚀**

---

**Last Updated:** February 7, 2026
**Status:** Production Ready
