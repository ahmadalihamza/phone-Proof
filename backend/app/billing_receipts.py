"""Private payment receipt snapshots. No claim of tax invoice compliance."""
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from sqlalchemy import select

from .auth import current_user
from .billing import Transaction, PaymentReceipt
from .db import get_db

router = APIRouter(tags=['Billing'])


def owned_receipt(db, user, transaction_id):
    transaction = db.get(Transaction, str(transaction_id))
    if not transaction or transaction.user_id != user.id:
        raise HTTPException(404, 'Receipt not found')
    receipt = db.scalar(select(PaymentReceipt).where(PaymentReceipt.transaction_id == transaction.id))
    if not receipt:
        raise HTTPException(409, 'Receipt is available only after confirmed settlement; legacy records may require support')
    return receipt


@router.get('/transactions/{transaction_id}/receipt')
def receipt(transaction_id: UUID, user=Depends(current_user), db=Depends(get_db, scope='function')):
    item = owned_receipt(db, user, transaction_id)
    return {'id': item.id, 'document': item.document, 'issued_at': item.created_at}


def receipt_pdf(item):
    from .pdf_layout import render
    data = item.document
    content = [['Title','PhoneProof PK — Payment receipt']]
    if data['development']:
        content.append(['Heading2','DEVELOPMENT PAYMENT — NOT REAL MONEY'])
    rows = [(label, data.get(key)) for label, key in [
        ('Transaction ID', 'transaction_id'), ('Customer', 'customer'), ('Purchased item', 'description'),
        ('Amount', 'amount'), ('Currency', 'currency'), ('Confirmed at (UTC)', 'paid_at'),
        ('Payment method', 'payment_method'), ('Provider reference', 'provider_reference'),
        ('Inspection', 'inspection_id')]]
    rows.insert(0, ('Receipt ID', item.id))
    content.append(['receipt', [[k, str(v) if v is not None else 'Not supplied'] for k, v in rows]])
    content.append(['BodyText','Status at issue: PAID. This receipt records the original settlement. '
                    'Check transaction history for subsequent refunds. This document is not a tax invoice.'])
    return render(content,'PhoneProof payment receipt',item.id)


@router.get('/transactions/{transaction_id}/receipt/pdf')
@router.get('/invoices/{transaction_id}/pdf')
def download_receipt(transaction_id: UUID, user=Depends(current_user), db=Depends(get_db, scope='function')):
    item = owned_receipt(db, user, transaction_id)
    return Response(receipt_pdf(item), media_type='application/pdf', headers={
        'Cache-Control': 'no-store', 'Content-Disposition': f'attachment; filename="PhoneProof-receipt-{item.id}.pdf"'})
