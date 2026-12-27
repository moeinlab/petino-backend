from datetime import date
from fastapi import APIRouter, Body, Depends, File, Form, Query, UploadFile
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.core.config import settings
from app.models import User, Pet, Service, BlockedSlot, Reservation
from app.core.deps import get_current_user, require_role
from app.schemas.auth import (
    Role, CenterType, RegisterIn, LoginIn, RefreshIn, ChangePasswordIn, ProfilePatch,
    UserOut, TokenOut, RefreshOut,
)
from app.schemas.center import (
    CenterCreate, CenterPatch, CenterOut, PublicCenterDetail, WorkingHoursReplace,
    ServiceCreate, ServicePatch, ServiceOut, AdminServiceList, ServiceList,
    BlockedSlotCreate, BlockedSlotOut, AvailabilityOut, CenterPage,
    CenterCitiesOut, WorkingHoursOut, BlockedSlotList, StatusOut, DocumentOut,
)
from app.schemas.pet import PetCreate, PetPatch, PetOut, PetList
from app.schemas.reservation import (
    ReservationCreate, ReservationOut, ReservationPage, ReservationCancel, ReservationStatus,
    CancelOut, VerifyPaymentIn, VerifyPaymentOut, PayOut, PayIn,
)
from app.schemas.admin import (
    RejectCenterIn, AdminCenterPage, AdminUserPage, ToggleActiveOut,
    AdminUserCreate, AdminUserPatch, ResetPasswordIn, AdminUserOut,
    AdminCenterCreate, AdminCenterPatch, CenterActionIn, AdminCenterPageFull, AdminCenterOut,
    AdminServiceCreate, AdminServicePatch, AdminServicePage, AdminServiceOut,
    AdminPetCreate, AdminPetPatch, AdminPetPage, AdminPetOut,
    AdminReservationPage, AdminReservationDetail,
    CenterAdminReservationPage, CenterAdminReservationOut,
)
from app.schemas.notification import NotificationPage, UnreadCount
from app.schemas.daily_capacity import (DailyCapacityCreate, DailyCapacityPatch, DailyCapacityBulk, DailyCapacityPage, DailyCapacityOut, DailyCapacityBulkOut)
from app.services import auth as auth_service
from app.services import pets as pet_service
from app.services import centers as center_service
from app.services import center_admin as center_admin_service
from app.services import admin as admin_service
from app.services import notifications as notification_service
from app.services import admin_center as admin_center_service
from app.services import admin_service as admin_service_crud
from app.services import admin_user as admin_user_service
from app.services import admin_pet as admin_pet_service
from app.services import admin_reservation as admin_reservation_service
from app.services.reservations import (
    create_reservation, make_payment_link,
    verify_payment, cancel_reservation, list_user_reservations,
    get_user_reservation,
)

router = APIRouter()


# AUTH
@router.post("/auth/register", response_model=UserOut, status_code=201)
async def register(data: RegisterIn, db: AsyncSession = Depends(get_db)) -> User:
    return await auth_service.register(db, data)


@router.post("/auth/login", response_model=TokenOut)
async def login(data: LoginIn, db: AsyncSession = Depends(get_db)) -> dict[str, object]:
    access, refresh, user = await auth_service.login(db, data.identifier, data.password)
    return {
        "access_token": access,
        "refresh_token": refresh,
        "token_type": "bearer",
        "user": user,
    }


@router.post("/auth/refresh", response_model=RefreshOut)
async def refresh(data: RefreshIn, db: AsyncSession = Depends(get_db)) -> dict[str, str]:
    return {
        "access_token": await auth_service.refresh(db, data.refresh_token),
        "token_type": "bearer",
    }


@router.post("/auth/logout", status_code=204)
async def logout(user: User = Depends(get_current_user)) -> Response:
    return Response(status_code=204)


@router.get("/auth/me", response_model=UserOut)
async def me(user: User = Depends(get_current_user)) -> User:
    return user


@router.patch("/auth/me", response_model=UserOut)
async def patch_me(
    data: ProfilePatch,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> User:
    return await auth_service.patch_profile(db, user, data)


@router.post("/auth/me/photo", response_model=UserOut)
async def upload_profile_photo(
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> User:
    content = await file.read(settings.MAX_UPLOAD_SIZE + 1)
    return await auth_service.upload_profile_photo(
        db, user, file.filename, file.content_type, content
    )


@router.delete("/auth/me/photo", response_model=UserOut)
async def delete_profile_photo(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> User:
    return await auth_service.delete_profile_photo(db, user)


@router.post("/auth/change-password", status_code=204)
async def change_password(
    data: ChangePasswordIn,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Response:
    await auth_service.change_password(user, data.old_password, data.new_password, db)
    return Response(status_code=204)


# PUBLIC CENTERS
@router.get("/centers", response_model=CenterPage)
async def list_centers(
    type: CenterType | None = None,
    city: str | None = None,
    open_now: bool | None = None,
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=12, ge=1),
    db: AsyncSession = Depends(get_db),
) -> dict[str, object]:
    return await center_service.list_centers(db, type, city, open_now, page, limit)


@router.get("/centers/cities", response_model=CenterCitiesOut)
async def center_cities(db: AsyncSession = Depends(get_db)) -> dict[str, list[str]]:
    return await center_service.list_center_cities(db)


@router.get("/centers/{center_id}", response_model=PublicCenterDetail)
async def center_detail(
    center_id: int, db: AsyncSession = Depends(get_db)
) -> dict[str, object]:
    return await center_service.get_public_center(db, center_id)


@router.get("/centers/{center_id}/services", response_model=ServiceList)
async def center_services(
    center_id: int, db: AsyncSession = Depends(get_db)
) -> dict[str, object]:
    return {"items": await center_service.list_public_services(db, center_id)}


@router.get("/centers/{center_id}/availability", response_model=AvailabilityOut)
async def center_availability(
    center_id: int,
    service_id: int,
    date_value: date | None = Query(default=None, alias="date"),
    start_date: date | None = None,
    end_date: date | None = None,
    db: AsyncSession = Depends(get_db),
) -> dict[str, object]:
    return await center_service.get_center_availability(
        db, center_id, service_id, date_value, start_date, end_date
    )


# PETS
@router.get("/pets", response_model=PetList)
async def list_pets(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_role("pet_owner")),
) -> dict[str, object]:
    return {"items": await pet_service.list_pets(db, user)}


@router.post("/pets", response_model=PetOut, status_code=201)
async def add_pet(
    data: PetCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_role("pet_owner")),
) -> Pet:
    return await pet_service.create_pet(db, user, data)


@router.get("/pets/{pet_id}", response_model=PetOut)
async def get_pet(
    pet_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_role("pet_owner")),
) -> Pet:
    return await pet_service.get_owned_pet(db, user, pet_id)


@router.patch("/pets/{pet_id}", response_model=PetOut)
async def patch_pet(
    pet_id: int,
    data: PetPatch,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_role("pet_owner")),
) -> Pet:
    return await pet_service.update_pet(db, user, pet_id, data)


@router.delete("/pets/{pet_id}", status_code=204)
async def delete_pet(
    pet_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_role("pet_owner")),
) -> Response:
    await pet_service.delete_pet(db, user, pet_id)
    return Response(status_code=204)


@router.post("/pets/{pet_id}/photo", response_model=PetOut)
async def upload_pet_photo(
    pet_id: int,
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_role("pet_owner")),
) -> Pet:
    content = await file.read(settings.MAX_UPLOAD_SIZE + 1)
    return await pet_service.upload_pet_photo(
        db, user, pet_id, file.filename, file.content_type, content
    )


@router.delete("/pets/{pet_id}/photo", response_model=PetOut)
async def delete_pet_photo(
    pet_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_role("pet_owner")),
) -> Pet:
    return await pet_service.delete_pet_photo(db, user, pet_id)


# RESERVATIONS
@router.post("/reservations", response_model=ReservationOut, status_code=201)
async def reserve(
    data: ReservationCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_role("pet_owner")),
) -> Reservation:
    return await create_reservation(db, user, data)


@router.get("/reservations", response_model=ReservationPage)
async def list_reservations(
    status_filter: ReservationStatus | None = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=12, ge=1),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_role("pet_owner")),
) -> dict[str, object]:
    return await list_user_reservations(db, user, status_filter, page, limit)


@router.get("/reservations/{reservation_id}", response_model=ReservationOut)
async def get_reservation(
    reservation_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_role("pet_owner")),
) -> Reservation:
    return await get_user_reservation(db, user, reservation_id)


@router.post("/reservations/{reservation_id}/pay", response_model=PayOut)
async def pay(
    reservation_id: int,
    data: PayIn,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_role("pet_owner")),
) -> dict[str, str]:
    return {
        "payment_url": await make_payment_link(db, user, reservation_id, data.payment_type)
    }


@router.post(
    "/reservations/{reservation_id}/verify-payment",
    response_model=VerifyPaymentOut,
)
async def verify(
    reservation_id: int,
    data: VerifyPaymentIn,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_role("pet_owner")),
) -> dict[str, object]:
    state, reservation = await verify_payment(
        db, user, reservation_id, data.gateway_token, data.success
    )
    return {"status": state, "reservation": reservation}


@router.post("/reservations/{reservation_id}/cancel", response_model=CancelOut)
async def cancel(
    reservation_id: int,
    data: ReservationCancel,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_role("pet_owner")),
) -> dict[str, object]:
    refund, percentage = await cancel_reservation(
        db, user, reservation_id, data.reason
    )
    return {
        "status": "cancelled",
        "refund_amount": refund,
        "refund_percentage": percentage,
    }


# CENTER ADMIN
@router.get("/center-admin/center", response_model=CenterOut)
async def my_center(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_role("center_admin")),
) -> dict[str, object]:
    center = await center_service.get_owned_center(db, user)
    return center_service.center_out(center)


@router.post("/center-admin/center", response_model=CenterOut, status_code=201)
async def create_center(
    data: CenterCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_role("center_admin")),
) -> dict[str, object]:
    center = await center_service.create_owned_center(db, user, data)
    return center_service.center_out(center)


@router.patch("/center-admin/center", response_model=CenterOut)
async def patch_center(
    data: CenterPatch,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_role("center_admin")),
) -> dict[str, object]:
    center = await center_service.update_owned_center(db, user, data)
    return center_service.center_out(center)


@router.post("/center-admin/center/photo", response_model=CenterOut)
async def upload_center_photo(file: UploadFile = File(...), db: AsyncSession = Depends(get_db),
                              user: User = Depends(require_role("center_admin"))) -> dict[str, object]:
    content = await file.read(settings.MAX_UPLOAD_SIZE + 1)
    center = await center_admin_service.upload_center_photo(db, user, file.filename, file.content_type, content)
    return center_service.center_out(center)


@router.delete("/center-admin/center/photo", response_model=CenterOut)
async def delete_center_photo(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_role("center_admin")),
) -> dict[str, object]:
    center = await center_admin_service.delete_center_photo(db, user)
    return center_service.center_out(center)


@router.post("/center-admin/center/submit", response_model=StatusOut)
async def submit_center(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_role("center_admin")),
) -> dict[str, str]:
    return await center_service.submit_owned_center(db, user)


@router.post("/center-admin/center/documents", response_model=DocumentOut, status_code=201)
async def upload_document(
    file: UploadFile = File(...),
    doc_type: str = Form(..., min_length=1, max_length=100),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_role("center_admin")),
) -> dict[str, object]:
    content = await file.read(settings.MAX_UPLOAD_SIZE + 1)
    return await center_admin_service.upload_center_document(
        db, user, file.filename, file.content_type, doc_type, content
    )


@router.delete("/center-admin/center/documents/{document_id}", status_code=204)
async def delete_center_document(
    document_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_role("center_admin")),
) -> Response:
    await center_admin_service.delete_center_document(db, user, document_id)
    return Response(status_code=204)

@router.get("/center-admin/working-hours", response_model=WorkingHoursOut)
async def get_working_hours(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_role("center_admin")),
) -> dict[str, object]:
    return await center_admin_service.list_working_hours(db, user)


@router.put("/center-admin/working-hours", response_model=WorkingHoursOut)
async def put_working_hours(
    data: WorkingHoursReplace,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_role("center_admin")),
) -> dict[str, object]:
    return await center_admin_service.replace_working_hours(db, user, data)


@router.get("/center-admin/services", response_model=AdminServiceList)
async def admin_services(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_role("center_admin")),
) -> dict[str, object]:
    return await center_admin_service.list_center_services(db, user)


@router.post("/center-admin/services", response_model=ServiceOut, status_code=201)
async def add_service(
    data: ServiceCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_role("center_admin")),
) -> Service:
    return await center_admin_service.create_center_service(db, user, data)


@router.post("/center-admin/services/{service_id}/photo", response_model=ServiceOut)
async def upload_service_photo(service_id: int, file: UploadFile = File(...),
                               db: AsyncSession = Depends(get_db),
                               user: User = Depends(require_role("center_admin"))) -> Service:
    content = await file.read(settings.MAX_UPLOAD_SIZE + 1)
    return await center_admin_service.upload_service_photo(
        db, user, service_id, file.filename, file.content_type, content
    )


@router.delete("/center-admin/services/{service_id}/photo", response_model=ServiceOut)
async def delete_service_photo(
    service_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_role("center_admin")),
) -> Service:
    return await center_admin_service.delete_service_photo(db, user, service_id)


@router.patch("/center-admin/services/{service_id}", response_model=ServiceOut)
async def edit_service(
    service_id: int,
    data: ServicePatch,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_role("center_admin")),
) -> Service:
    return await center_admin_service.update_center_service(
        db, user, service_id, data
    )


@router.delete("/center-admin/services/{service_id}", status_code=204)
async def remove_service(
    service_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_role("center_admin")),
) -> Response:
    await center_admin_service.deactivate_center_service(db, user, service_id)
    return Response(status_code=204)


@router.get("/center-admin/daily-capacities", response_model=DailyCapacityPage)
async def get_daily_capacities(
    service_id: int, date_from: date, date_to: date,
    page: int = Query(default=1, ge=1), limit: int = Query(default=30, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_role("center_admin")),
):
    return await center_admin_service.list_daily_capacities(db, user, service_id, date_from, date_to, page, limit)


@router.post("/center-admin/daily-capacities", response_model=DailyCapacityOut, status_code=201)
async def add_daily_capacity(
    data: DailyCapacityCreate, db: AsyncSession = Depends(get_db),
    user: User = Depends(require_role("center_admin")),
):
    return await center_admin_service.create_daily_capacity(db, user, data)


@router.post("/center-admin/daily-capacities/bulk", response_model=DailyCapacityBulkOut)
async def bulk_daily_capacity(
    data: DailyCapacityBulk, db: AsyncSession = Depends(get_db),
    user: User = Depends(require_role("center_admin")),
):
    return await center_admin_service.bulk_upsert_daily_capacities(db, user, data)


@router.patch("/center-admin/daily-capacities/{capacity_id}", response_model=DailyCapacityOut)
async def patch_daily_capacity(
    capacity_id: int, data: DailyCapacityPatch, db: AsyncSession = Depends(get_db),
    user: User = Depends(require_role("center_admin")),
):
    return await center_admin_service.update_daily_capacity(db, user, capacity_id, data)


@router.delete("/center-admin/daily-capacities/{capacity_id}", status_code=204)
async def remove_daily_capacity(
    capacity_id: int, db: AsyncSession = Depends(get_db),
    user: User = Depends(require_role("center_admin")),
):
    await center_admin_service.delete_daily_capacity(db, user, capacity_id)
    return Response(status_code=204)


@router.get("/center-admin/blocked-slots", response_model=BlockedSlotList)
async def get_blocked_slots(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_role("center_admin")),
) -> dict[str, object]:
    return await center_admin_service.list_blocked_slots(db, user)


@router.post(
    "/center-admin/blocked-slots",
    response_model=BlockedSlotOut,
    status_code=201,
)
async def add_blocked_slot(
    data: BlockedSlotCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_role("center_admin")),
) -> BlockedSlot:
    return await center_admin_service.create_blocked_slot(db, user, data)


@router.delete("/center-admin/blocked-slots/{blocked_id}", status_code=204)
async def delete_blocked_slot(
    blocked_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_role("center_admin")),
) -> Response:
    await center_admin_service.delete_blocked_slot(db, user, blocked_id)
    return Response(status_code=204)


@router.get("/center-admin/reservations", response_model=CenterAdminReservationPage)
async def center_reservations(
    status_filter: ReservationStatus | None = Query(default=None, alias="status"),
    date_from: date | None = None,
    date_to: date | None = None,
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=12, ge=1),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_role("center_admin")),
) -> dict[str, object]:
    return await center_admin_service.list_center_reservations(
        db, user, status_filter, date_from, date_to, page, limit
    )


@router.get("/center-admin/reservations/{reservation_id}", response_model=CenterAdminReservationOut)
async def center_reservation_detail(
    reservation_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_role("center_admin")),
) -> dict[str, object]:
    return await center_admin_service.get_center_reservation(db, user, reservation_id)


# SYSTEM ADMIN
@router.get("/admin/centers", response_model=AdminCenterPageFull)
async def admin_centers(
    name: str | None = None, city: str | None = None,
    type: CenterType | None = None, status: str | None = None,
    owner_id: int | None = None,
    page: int = Query(default=1, ge=1), limit: int = Query(default=12, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_role("system_admin")),
):
    return await admin_center_service.list_centers(db, name, city, type, status, owner_id, page, limit)


@router.post("/admin/centers", response_model=AdminCenterOut, status_code=201)
async def admin_create_center(data: AdminCenterCreate, db: AsyncSession = Depends(get_db),
                              user: User = Depends(require_role("system_admin"))):
    return await admin_center_service.create_center(db, data)


@router.patch("/admin/centers/{center_id}", response_model=AdminCenterOut)
async def admin_patch_center(center_id: int, data: AdminCenterPatch,
                             db: AsyncSession = Depends(get_db),
                             user: User = Depends(require_role("system_admin"))):
    return await admin_center_service.update_center(db, center_id, data)


@router.post("/admin/centers/{center_id}/suspend", response_model=StatusOut)
async def admin_suspend_center(center_id: int, data: CenterActionIn = Body(default=CenterActionIn()),
                               db: AsyncSession = Depends(get_db),
                               user: User = Depends(require_role("system_admin"))):
    return await admin_center_service.suspend_center(db, center_id, data.reason)


@router.post("/admin/centers/{center_id}/activate", response_model=StatusOut)
async def admin_activate_center(center_id: int, db: AsyncSession = Depends(get_db),
                                user: User = Depends(require_role("system_admin"))):
    return await admin_center_service.activate_center(db, center_id)


@router.get("/admin/services", response_model=AdminServicePage)
async def admin_list_services(center_id: int | None = None, city: str | None = None,
                              name: str | None = None, is_active: bool | None = None,
                              page: int = Query(default=1, ge=1),
                              limit: int = Query(default=12, ge=1, le=100),
                              db: AsyncSession = Depends(get_db),
                              user: User = Depends(require_role("system_admin"))):
    return await admin_service_crud.list_services(db, center_id, city, name, is_active, page, limit)


@router.get("/admin/services/{service_id}")
async def admin_get_service(service_id: int, db: AsyncSession = Depends(get_db),
                            user: User = Depends(require_role("system_admin"))):
    return await admin_service_crud.get_service(db, service_id)


@router.post("/admin/services", response_model=AdminServiceOut, status_code=201)
async def admin_create_service(data: AdminServiceCreate, db: AsyncSession = Depends(get_db),
                               user: User = Depends(require_role("system_admin"))):
    return await admin_service_crud.create_service(db, data)


@router.patch("/admin/services/{service_id}")
async def admin_patch_service(service_id: int, data: AdminServicePatch,
                              db: AsyncSession = Depends(get_db),
                              user: User = Depends(require_role("system_admin"))):
    return await admin_service_crud.update_service(db, service_id, data)


@router.delete("/admin/services/{service_id}", status_code=204)
async def admin_delete_service(service_id: int, db: AsyncSession = Depends(get_db),
                               user: User = Depends(require_role("system_admin"))):
    await admin_service_crud.deactivate_service(db, service_id)
    return Response(status_code=204)


@router.get("/admin/pets", response_model=AdminPetPage)
async def admin_list_pets(owner_id: int | None = None, species: str | None = None,
                          is_deleted: bool | None = None,
                          page: int = Query(default=1, ge=1),
                          limit: int = Query(default=12, ge=1, le=100),
                          db: AsyncSession = Depends(get_db),
                          user: User = Depends(require_role("system_admin"))):
    return await admin_pet_service.list_pets(db, owner_id, species, is_deleted, page, limit)


@router.get("/admin/pets/{pet_id}")
async def admin_get_pet(pet_id: int, db: AsyncSession = Depends(get_db),
                        user: User = Depends(require_role("system_admin"))):
    return await admin_pet_service.get_pet(db, pet_id)


@router.post("/admin/pets", response_model=AdminPetOut, status_code=201)
async def admin_create_pet(data: AdminPetCreate, db: AsyncSession = Depends(get_db),
                           user: User = Depends(require_role("system_admin"))):
    return await admin_pet_service.create_pet(db, data)


@router.patch("/admin/pets/{pet_id}")
async def admin_patch_pet(pet_id: int, data: AdminPetPatch,
                          db: AsyncSession = Depends(get_db),
                          user: User = Depends(require_role("system_admin"))):
    return await admin_pet_service.update_pet(db, pet_id, data)


@router.delete("/admin/pets/{pet_id}", status_code=204)
async def admin_delete_pet(pet_id: int, db: AsyncSession = Depends(get_db),
                           user: User = Depends(require_role("system_admin"))):
    await admin_pet_service.delete_pet(db, pet_id)
    return Response(status_code=204)

@router.post("/admin/pets/{pet_id}/activate", response_model=AdminPetOut)
async def admin_activate_pet(pet_id: int, db: AsyncSession = Depends(get_db),
                             user: User = Depends(require_role("system_admin"))):
    return await admin_pet_service.activate_pet(db, pet_id)


@router.get("/admin/reservations", response_model=AdminReservationPage)
async def admin_list_reservations(center_id: int | None = None, user_id: int | None = None,
                                  pet_id: int | None = None, status: str | None = None,
                                  date_from: date | None = None, date_to: date | None = None,
                                  payment_status: str | None = None,
                                  page: int = Query(default=1, ge=1),
                                  limit: int = Query(default=12, ge=1, le=100),
                                  db: AsyncSession = Depends(get_db),
                                  user: User = Depends(require_role("system_admin"))):
    return await admin_reservation_service.list_reservations(
        db, center_id, user_id, pet_id, status, date_from, date_to, payment_status, page, limit
    )


@router.get("/admin/reservations/{reservation_id}", response_model=AdminReservationDetail)
async def admin_get_reservation(reservation_id: int, db: AsyncSession = Depends(get_db),
                                user: User = Depends(require_role("system_admin"))):
    return await admin_reservation_service.get_reservation(db, reservation_id)


@router.get("/admin/centers/pending", response_model=AdminCenterPage)
async def pending_centers(
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=12, ge=1),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_role("system_admin")),
) -> dict[str, object]:
    return await admin_service.list_pending_centers(db, page, limit)


@router.get("/admin/centers/{center_id}", response_model=AdminCenterOut)
async def admin_center_detail(
    center_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_role("system_admin")),
) -> dict[str, object]:
    return await admin_center_service.get_center(db, center_id)


@router.post("/admin/centers/{center_id}/approve", response_model=StatusOut)
async def approve_center(
    center_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_role("system_admin")),
) -> dict[str, str]:
    return await admin_service.approve_center(db, center_id)


@router.post("/admin/centers/{center_id}/reject", response_model=StatusOut)
async def reject_center(
    center_id: int,
    data: RejectCenterIn,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_role("system_admin")),
) -> dict[str, str]:
    return await admin_service.reject_center(db, center_id, data)


@router.get("/admin/users", response_model=AdminUserPage)
async def admin_users(
    role: Role | None = None,
    is_active: bool | None = None,
    search: str | None = None,
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=12, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_role("system_admin")),
) -> dict[str, object]:
    return await admin_user_service.list_users(db, role, is_active, search, page, limit)


@router.get("/admin/users/{user_id}")
async def admin_get_user(user_id: int, db: AsyncSession = Depends(get_db),
                         user: User = Depends(require_role("system_admin"))):
    return await admin_user_service.get_user(db, user_id)


@router.post("/admin/users", response_model=AdminUserOut, status_code=201)
async def admin_create_user(data: AdminUserCreate, db: AsyncSession = Depends(get_db),
                            user: User = Depends(require_role("system_admin"))):
    return await admin_user_service.create_user(db, data)


@router.patch("/admin/users/{user_id}")
async def admin_patch_user(user_id: int, data: AdminUserPatch,
                           db: AsyncSession = Depends(get_db),
                           user: User = Depends(require_role("system_admin"))):
    return await admin_user_service.update_user(db, user, user_id, data)


@router.post("/admin/users/{user_id}/toggle-active", response_model=ToggleActiveOut)
async def admin_toggle_user_post(user_id: int, db: AsyncSession = Depends(get_db),
                                 user: User = Depends(require_role("system_admin"))):
    return await admin_user_service.toggle_user_active(db, user, user_id)


@router.post("/admin/users/{user_id}/reset-password", status_code=204)
async def admin_reset_password(user_id: int, data: ResetPasswordIn,
                               db: AsyncSession = Depends(get_db),
                               user: User = Depends(require_role("system_admin"))):
    await admin_user_service.reset_password(db, user_id, data.new_password)
    return Response(status_code=204)


@router.patch("/admin/users/{user_id}/toggle-active", response_model=ToggleActiveOut)
async def toggle_user(
    user_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_role("system_admin")),
) -> dict[str, bool]:
    return await admin_user_service.toggle_user_active(db, user, user_id)


# NOTIFICATIONS
@router.get("/notifications", response_model=NotificationPage)
async def list_notifications(
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=12, ge=1),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, object]:
    return await notification_service.list_notifications(db, user, page, limit)


@router.post("/notifications/{notification_id}/read", status_code=204)
async def read_notification(
    notification_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Response:
    await notification_service.mark_notification_read(db, user, notification_id)
    return Response(status_code=204)


@router.post("/notifications/read-all", status_code=204)
async def read_all_notifications(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Response:
    await notification_service.mark_all_notifications_read(db, user)
    return Response(status_code=204)


@router.get("/notifications/unread-count", response_model=UnreadCount)
async def unread_count(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, int]:
    return await notification_service.get_unread_count(db, user)
