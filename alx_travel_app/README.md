## 💳 Chapa Payment Integration

This project integrates **Chapa API** for handling payments securely.

### Workflow
1. User creates a booking.
2. Payment initiation via `/api/payments/initiate/<booking_id>/`
3. Redirects user to Chapa’s checkout page.
4. After payment, verify using `/api/payments/verify/<transaction_id>/`
5. Payment status is updated (`Pending` → `Completed` or `Failed`).

### Environment Variables
```env
CHAPA_SECRET_KEY=your_chapa_secret_key
CHAPA_BASE_URL=https://api.chapa.co/v1
