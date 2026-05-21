#!/bin/bash
#
# Database Backup Script
#
# Automated backup of PostgreSQL database to S3/MinIO/Local storage
#
# Features:
# - Full database dump
# - Compressed backups (.gz)
# - Retention policy (keep last N backups)
# - S3/MinIO upload
# - Slack/Email notifications
# - Encryption support
#
# Usage:
#   ./backup_db.sh                          # Local backup only
#   ./backup_db.sh --s3                     # Upload to S3
#   ./backup_db.sh --encrypt --key=mykey    # Encrypted backup
#   ./backup_db.sh --retention=7            # Keep last 7 days
#

set -euo pipefail

# ==================== Configuration ====================

# Database configuration
DB_HOST="${DB_HOST:-localhost}"
DB_PORT="${DB_PORT:-5432}"
DB_NAME="${DB_NAME:-tradingbot}"
DB_USER="${DB_USER:-postgres}"
DB_PASSWORD="${DB_PASSWORD:-}"

# Backup configuration
BACKUP_DIR="${BACKUP_DIR:-/var/backups/postgres}"
BACKUP_RETENTION_DAYS="${BACKUP_RETENTION_DAYS:-7}"
TIMESTAMP=$(date +"%Y%m%d_%H%M%S")
BACKUP_FILENAME="backup_${DB_NAME}_${TIMESTAMP}.sql.gz"
BACKUP_PATH="${BACKUP_DIR}/${BACKUP_FILENAME}"

# S3 configuration
S3_ENABLED="${S3_ENABLED:-false}"
S3_BUCKET="${S3_BUCKET:-tradingbot-backups}"
S3_ENDPOINT="${S3_ENDPOINT:-s3.amazonaws.com}"  # Use MinIO endpoint for local
S3_REGION="${S3_REGION:-us-east-1}"
AWS_ACCESS_KEY_ID="${AWS_ACCESS_KEY_ID:-}"
AWS_SECRET_ACCESS_KEY="${AWS_SECRET_ACCESS_KEY:-}"

# Encryption
ENCRYPT_BACKUP="${ENCRYPT_BACKUP:-false}"
ENCRYPTION_KEY="${ENCRYPTION_KEY:-}"

# Notification
SLACK_WEBHOOK_URL="${SLACK_WEBHOOK_URL:-}"
EMAIL_TO="${EMAIL_TO:-}"

# Logging
LOG_FILE="${BACKUP_DIR}/backup.log"

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# ==================== Functions ====================

log() {
    local level=$1
    shift
    local message="$@"
    local timestamp=$(date +"%Y-%m-%d %H:%M:%S")
    
    echo -e "${timestamp} [${level}] ${message}" | tee -a "${LOG_FILE}"
}

log_info() {
    log "INFO" "${GREEN}$@${NC}"
}

log_warn() {
    log "WARN" "${YELLOW}$@${NC}"
}

log_error() {
    log "ERROR" "${RED}$@${NC}"
}

send_slack_notification() {
    local message=$1
    local status=$2  # success or failure
    
    if [[ -z "${SLACK_WEBHOOK_URL}" ]]; then
        return 0
    fi
    
    local color="good"
    if [[ "${status}" == "failure" ]]; then
        color="danger"
    fi
    
    local payload=$(cat <<EOF
{
    "attachments": [
        {
            "color": "${color}",
            "title": "Database Backup ${status}",
            "text": "${message}",
            "footer": "DB Backup Script",
            "ts": $(date +%s)
        }
    ]
}
EOF
)
    
    curl -X POST -H 'Content-type: application/json' \
        --data "${payload}" \
        "${SLACK_WEBHOOK_URL}" &> /dev/null || true
}

send_email_notification() {
    local subject=$1
    local body=$2
    
    if [[ -z "${EMAIL_TO}" ]]; then
        return 0
    fi
    
    echo "${body}" | mail -s "${subject}" "${EMAIL_TO}" || true
}

check_prerequisites() {
    log_info "Checking prerequisites..."
    
    # Check pg_dump
    if ! command -v pg_dump &> /dev/null; then
        log_error "pg_dump not found. Install postgresql-client."
        exit 1
    fi
    
    # Check gzip
    if ! command -v gzip &> /dev/null; then
        log_error "gzip not found."
        exit 1
    fi
    
    # Check aws cli if S3 enabled
    if [[ "${S3_ENABLED}" == "true" ]]; then
        if ! command -v aws &> /dev/null; then
            log_error "aws cli not found. Install awscli."
            exit 1
        fi
    fi
    
    # Check openssl if encryption enabled
    if [[ "${ENCRYPT_BACKUP}" == "true" ]]; then
        if ! command -v openssl &> /dev/null; then
            log_error "openssl not found."
            exit 1
        fi
        
        if [[ -z "${ENCRYPTION_KEY}" ]]; then
            log_error "Encryption key not provided."
            exit 1
        fi
    fi
    
    # Create backup directory
    mkdir -p "${BACKUP_DIR}"
    
    log_info "Prerequisites check passed [OK]"
}

perform_backup() {
    log_info "Starting database backup for ${DB_NAME}..."
    
    export PGPASSWORD="${DB_PASSWORD}"
    
    # Perform backup with pg_dump
    if pg_dump \
        --host="${DB_HOST}" \
        --port="${DB_PORT}" \
        --username="${DB_USER}" \
        --dbname="${DB_NAME}" \
        --format=plain \
        --no-owner \
        --no-acl \
        --verbose \
        2>> "${LOG_FILE}" | gzip > "${BACKUP_PATH}"; then
        
        log_info "Backup completed successfully: ${BACKUP_FILENAME}"
        
        # Get backup size
        local size=$(du -h "${BACKUP_PATH}" | cut -f1)
        log_info "Backup size: ${size}"
        
        return 0
    else
        log_error "Backup failed!"
        return 1
    fi
}

encrypt_backup() {
    if [[ "${ENCRYPT_BACKUP}" != "true" ]]; then
        return 0
    fi
    
    log_info "Encrypting backup..."
    
    local encrypted_file="${BACKUP_PATH}.enc"
    
    openssl enc -aes-256-cbc \
        -salt \
        -in "${BACKUP_PATH}" \
        -out "${encrypted_file}" \
        -k "${ENCRYPTION_KEY}"
    
    if [[ $? -eq 0 ]]; then
        # Remove unencrypted backup
        rm -f "${BACKUP_PATH}"
        
        # Update backup path
        BACKUP_PATH="${encrypted_file}"
        BACKUP_FILENAME="${BACKUP_FILENAME}.enc"
        
        log_info "Backup encrypted successfully [OK]"
    else
        log_error "Encryption failed!"
        return 1
    fi
}

upload_to_s3() {
    if [[ "${S3_ENABLED}" != "true" ]]; then
        return 0
    fi
    
    log_info "Uploading backup to S3..."
    
    # Configure AWS CLI
    export AWS_ACCESS_KEY_ID="${AWS_ACCESS_KEY_ID}"
    export AWS_SECRET_ACCESS_KEY="${AWS_SECRET_ACCESS_KEY}"
    
    # Upload to S3
    if aws s3 cp "${BACKUP_PATH}" \
        "s3://${S3_BUCKET}/${BACKUP_FILENAME}" \
        --endpoint-url "https://${S3_ENDPOINT}" \
        --region "${S3_REGION}" \
        --storage-class STANDARD_IA; then
        
        log_info "Backup uploaded to S3 successfully [OK]"
        log_info "S3 location: s3://${S3_BUCKET}/${BACKUP_FILENAME}"
        
        return 0
    else
        log_error "S3 upload failed!"
        return 1
    fi
}

cleanup_old_backups() {
    log_info "Cleaning up old backups (retention: ${BACKUP_RETENTION_DAYS} days)..."
    
    # Local cleanup
    find "${BACKUP_DIR}" -name "backup_${DB_NAME}_*.sql.gz*" -type f -mtime +${BACKUP_RETENTION_DAYS} -delete
    
    local deleted_count=$(find "${BACKUP_DIR}" -name "backup_${DB_NAME}_*.sql.gz*" -type f -mtime +${BACKUP_RETENTION_DAYS} | wc -l)
    log_info "Deleted ${deleted_count} local backups older than ${BACKUP_RETENTION_DAYS} days"
    
    # S3 cleanup (if enabled)
    if [[ "${S3_ENABLED}" == "true" ]]; then
        local cutoff_date=$(date -d "${BACKUP_RETENTION_DAYS} days ago" +"%Y-%m-%d")
        
        # List and delete old S3 backups
        aws s3 ls "s3://${S3_BUCKET}/" \
            --endpoint-url "https://${S3_ENDPOINT}" \
            --region "${S3_REGION}" | \
        while read -r line; do
            local backup_date=$(echo $line | awk '{print $1}')
            local backup_file=$(echo $line | awk '{print $4}')
            
            if [[ "${backup_date}" < "${cutoff_date}" ]]; then
                aws s3 rm "s3://${S3_BUCKET}/${backup_file}" \
                    --endpoint-url "https://${S3_ENDPOINT}" \
                    --region "${S3_REGION}"
                
                log_info "Deleted S3 backup: ${backup_file}"
            fi
        done
    fi
}

verify_backup() {
    log_info "Verifying backup integrity..."
    
    if [[ "${ENCRYPT_BACKUP}" == "true" ]]; then
        # Verify encrypted file
        if openssl enc -aes-256-cbc -d -in "${BACKUP_PATH}" -k "${ENCRYPTION_KEY}" | gzip -t; then
            log_info "Backup verification passed [OK]"
            return 0
        else
            log_error "Backup verification failed!"
            return 1
        fi
    else
        # Verify gzip file
        if gzip -t "${BACKUP_PATH}"; then
            log_info "Backup verification passed [OK]"
            return 0
        else
            log_error "Backup verification failed!"
            return 1
        fi
    fi
}

# ==================== Main ====================

main() {
    log_info "=========================================="
    log_info "Starting database backup process"
    log_info "=========================================="
    
    local start_time=$(date +%s)
    
    # Check prerequisites
    check_prerequisites
    
    # Perform backup
    if ! perform_backup; then
        local message="Database backup failed for ${DB_NAME}"
        log_error "${message}"
        send_slack_notification "${message}" "failure"
        send_email_notification "DB Backup Failed" "${message}"
        exit 1
    fi
    
    # Encrypt backup
    if ! encrypt_backup; then
        log_error "Backup encryption failed"
        exit 1
    fi
    
    # Verify backup
    if ! verify_backup; then
        log_error "Backup verification failed"
        exit 1
    fi
    
    # Upload to S3
    if ! upload_to_s3; then
        log_warn "S3 upload failed, but local backup is available"
    fi
    
    # Cleanup old backups
    cleanup_old_backups
    
    local end_time=$(date +%s)
    local duration=$((end_time - start_time))
    
    log_info "=========================================="
    log_info "Backup process completed successfully in ${duration}s"
    log_info "Backup location: ${BACKUP_PATH}"
    log_info "=========================================="
    
    # Send success notification
    local message="Database backup completed successfully for ${DB_NAME} (${duration}s)"
    send_slack_notification "${message}" "success"
    send_email_notification "DB Backup Success" "${message}"
}

# Parse command line arguments
while [[ $# -gt 0 ]]; do
    case $1 in
        --s3)
            S3_ENABLED=true
            shift
            ;;
        --encrypt)
            ENCRYPT_BACKUP=true
            shift
            ;;
        --key=*)
            ENCRYPTION_KEY="${1#*=}"
            shift
            ;;
        --retention=*)
            BACKUP_RETENTION_DAYS="${1#*=}"
            shift
            ;;
        *)
            log_error "Unknown option: $1"
            exit 1
            ;;
    esac
done

# Run main function
main
