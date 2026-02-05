# SmartShop POS - Database Schema

## Tables Overview

### Core Tables

#### users
- User accounts and authentication
- Fields: id, username, password, full_name, email, phone, role_id, is_active

#### roles
- User roles and permissions
- Fields: id, name, description, permissions

#### products
- Product catalog
- Fields: id, barcode, name, category, brand, unit, purchase_price, sale_price, stock_quantity, warranty_days

#### sales
- Sales transactions
- Fields: id, invoice_no, customer_id, user_id, total_amount, discount, tax, paid_amount, due_amount, payment_method

#### sale_items
- Individual items in each sale
- Fields: id, sale_id, product_id, quantity, unit_price, total_price, discount

#### customers
- Customer database
- Fields: id, name, phone, email, address, customer_group_id, loyalty_points, total_purchase

### Extended Tables

#### services
- Service/repair requests
- Fields: id, service_no, customer_id, product_id, issue_description, service_charges, status

#### quotations
- Sales quotations
- Fields: id, quotation_no, customer_id, user_id, total_amount, discount, tax, valid_until, status

#### warranties
- Product warranties
- Fields: id, warranty_no, sale_id, product_id, customer_id, warranty_start, warranty_end, status

#### expenses
- Business expenses
- Fields: id, expense_no, category_id, description, amount, payment_method, expense_date

#### online_orders
- Online orders
- Fields: id, order_no, customer_id, total_amount, delivery_address, delivery_status, tracking_id

### Logging Tables

#### sms_logs
- SMS delivery logs
- Fields: id, phone, message, status, sent_at, error_message

#### backup_logs
- Backup operation logs
- Fields: id, backup_file, backup_size, status, created_at

## Relationships

- sales → customers (many-to-one)
- sales → users (many-to-one)
- sale_items → sales (many-to-one)
- sale_items → products (many-to-one)
- warranties → products (many-to-one)
- warranties → customers (many-to-one)
- services → products (many-to-one)
- services → customers (many-to-one)

## Indexes

- sales: created_at
- products: barcode
- customers: phone
