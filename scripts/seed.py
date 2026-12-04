import asyncio
from datetime import time
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import hash_password
from app.db.session import SessionLocal
from app.models import Center, Pet, Service, User, WorkingHour


async def get_or_create_user(
    db: AsyncSession,
    *,
    full_name: str,
    username: str,
    email: str,
    password: str,
    role: str,
    center_type: str | None,
) -> User:
    user = (await db.execute(
        select(User).where(User.username == username)
    )).scalar_one_or_none()
    if user is not None:
        return user
    user = User(
        full_name=full_name,
        username=username,
        email=email,
        password_hash=hash_password(password),
        role=role,
        center_type=center_type,
    )
    db.add(user)
    await db.flush()
    return user


async def get_or_create_center(
    db: AsyncSession,
    owner: User,
    *,
    center_type: str,
    name: str,
    description: str,
    phone: str,
    address_text: str,
    city: str,
    opening: time,
    closing: time,
    closed_day: int,
    services: list[tuple[str, str, int, int]],
) -> Center:
    center = (await db.execute(
        select(Center).where(Center.owner_id == owner.id)
    )).scalar_one_or_none()
    if center is None:
        center = Center(
            owner_id=owner.id,
            type=center_type,
            name=name,
            description=description,
            phone=phone,
            address_text=address_text,
            city=city,
            status="approved",
        )
        db.add(center)
        await db.flush()

    existing_hours = (await db.execute(
        select(WorkingHour).where(WorkingHour.center_id == center.id)
    )).scalars().all()
    by_day = {hour.day_of_week: hour for hour in existing_hours}
    for day in range(7):
        if day not in by_day:
            is_closed = day == closed_day
            db.add(WorkingHour(
                center_id=center.id,
                day_of_week=day,
                open_time=opening,
                close_time=closing,
                is_closed=is_closed,
            ))

    existing_services = (await db.execute(
        select(Service).where(Service.center_id == center.id)
    )).scalars().all()
    existing_names = {service.name for service in existing_services}
    for service_name, description_text, price, duration in services:
        if service_name not in existing_names:
            db.add(Service(
                center_id=center.id,
                name=service_name,
                description=description_text,
                price=price,
                duration_minutes=duration,
                capacity_per_slot=1,
                payment_methods=["online", "in_person"],
                acceptance_conditions="",
                is_active=True,
            ))
    return center


async def seed() -> None:
    async with SessionLocal() as db:
        async with db.begin():
            await get_or_create_user(
                db,
                full_name="PETINO System Admin",
                username="admin",
                email="admin@petino.ir",
                password="Admin@123",
                role="system_admin",
                center_type=None,
            )
            vet_admin = await get_or_create_user(
                db,
                full_name="Vet Center Admin",
                username="vet_admin",
                email="vet@petino.ir",
                password="Vet@123",
                role="center_admin",
                center_type="vet",
            )
            grooming_admin = await get_or_create_user(
                db,
                full_name="Grooming Center Admin",
                username="groom_admin",
                email="groom@petino.ir",
                password="Groom@123",
                role="center_admin",
                center_type="grooming",
            )
            pet_owner = await get_or_create_user(
                db,
                full_name="Ali",
                username="ali",
                email="ali@example.com",
                password="Ali@123",
                role="pet_owner",
                center_type=None,
            )

            await get_or_create_center(
                db,
                vet_admin,
                center_type="vet",
                name="کلینیک دامپزشکی پت",
                description="خدمات دامپزشکی",
                phone="0000000000",
                address_text="آدرس نمونه",
                city="تهران",
                opening=time(9),
                closing=time(18),
                closed_day=6,
                services=[
                    ("معاینه عمومی", "معاینه عمومی حیوانات", 200000, 30),
                    ("واکسیناسیون", "خدمات واکسیناسیون", 350000, 15),
                ],
            )
            await get_or_create_center(
                db,
                grooming_admin,
                center_type="grooming",
                name="آرایشگاه پت شاین",
                description="خدمات آرایش و نظافت حیوانات",
                phone="0000000000",
                address_text="آدرس نمونه",
                city="تهران",
                opening=time(10),
                closing=time(20),
                closed_day=0,
                services=[
                    ("شست‌وشو", "شست‌وشوی حیوانات", 150000, 45),
                    ("اصلاح کامل", "اصلاح کامل مو", 400000, 90),
                ],
            )

            for pet_name, species, gender in [
                ("پشمک", "dog", "male"),
                ("ملوس", "cat", "female"),
            ]:
                existing_pet = (await db.execute(
                    select(Pet).where(
                        Pet.owner_id == pet_owner.id,
                        Pet.name == pet_name,
                    )
                )).scalar_one_or_none()
                if existing_pet is None:
                    db.add(Pet(
                        owner_id=pet_owner.id,
                        name=pet_name,
                        species=species,
                        gender=gender,
                    ))

    print("PETINO seed data is ready.")


if __name__ == "__main__":
    asyncio.run(seed())
