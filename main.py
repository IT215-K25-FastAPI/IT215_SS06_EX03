from enum import Enum
from typing import Optional

from fastapi import FastAPI, HTTPException, Query, status
from pydantic import BaseModel, Field, field_validator

app = FastAPI(title="Room Booking Management API")


class RoomStatus(str, Enum):
    AVAILABLE = "AVAILABLE"
    IN_USE = "IN_USE"
    MAINTENANCE = "MAINTENANCE"


class Slot(str, Enum):
    MORNING = "MORNING"
    AFTERNOON = "AFTERNOON"
    EVENING = "EVENING"


rooms = [
    {
        "id": 1,
        "code": "R101",
        "name": "Room 101",
        "capacity": 30,
        "status": "AVAILABLE",
    },
    {
        "id": 2,
        "code": "R102",
        "name": "Room 102",
        "capacity": 20,
        "status": "AVAILABLE",
    },
    {
        "id": 3,
        "code": "R103",
        "name": "Room 103",
        "capacity": 40,
        "status": "MAINTENANCE",
    },
]

room_bookings = [
    {
        "id": 1,
        "room_id": 1,
        "class_name": "Python Basic",
        "student_count": 25,
        "date": "2026-07-01",
        "slot": "MORNING",
    }
]

next_room_id = 4
next_booking_id = 2


class RoomBase(BaseModel):
    code: str = Field(..., min_length=1, description="Mã phòng, không được trùng")
    name: str = Field(..., min_length=1, description="Tên phòng, không được rỗng")
    capacity: int = Field(..., description="Sức chứa, phải > 0")
    status: RoomStatus = Field(..., description="AVAILABLE | IN_USE | MAINTENANCE")

    @field_validator("name")
    @classmethod
    def name_khong_rong(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("name không được rỗng")
        return v

    @field_validator("capacity")
    @classmethod
    def capacity_phai_duong(cls, v: int) -> int:
        if v <= 0:
            raise ValueError("capacity phải lớn hơn 0")
        return v


class RoomCreate(RoomBase):
    pass


class RoomUpdate(RoomBase):
    pass


class RoomOut(RoomBase):
    id: int


class RoomBookingCreate(BaseModel):
    room_id: int
    class_name: str = Field(..., min_length=1, description="Tên lớp, không được rỗng")
    student_count: int = Field(..., description="Số học viên, phải > 0")
    date: str = Field(..., description="Định dạng YYYY-MM-DD")
    slot: Slot = Field(..., description="MORNING | AFTERNOON | EVENING")

    @field_validator("class_name")
    @classmethod
    def class_name_khong_rong(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("class_name không được rỗng")
        return v

    @field_validator("student_count")
    @classmethod
    def student_count_phai_duong(cls, v: int) -> int:
        if v <= 0:
            raise ValueError("student_count phải lớn hơn 0")
        return v


class RoomBookingOut(RoomBookingCreate):
    id: int


def find_room_or_404(room_id: int) -> dict:
    for room in rooms:
        if room["id"] == room_id:
            return room
    raise HTTPException(status_code=404, detail="Room not found")


def is_code_trung(code: str, exclude_id: Optional[int] = None) -> bool:
    for room in rooms:
        if room["code"].lower() == code.lower() and room["id"] != exclude_id:
            return True
    return False


def is_lich_trung(room_id: int, date: str, slot: str) -> bool:
    for booking in room_bookings:
        if (
            booking["room_id"] == room_id
            and booking["date"] == date
            and booking["slot"] == slot
        ):
            return True
    return False


@app.post("/rooms", response_model=RoomOut, status_code=status.HTTP_201_CREATED)
def create_room(room: RoomCreate):
    global next_room_id

    if is_code_trung(room.code):
        raise HTTPException(status_code=400, detail=f"code '{room.code}' đã tồn tại")

    new_room = {"id": next_room_id, **room.model_dump()}
    rooms.append(new_room)
    next_room_id += 1
    return new_room


@app.get("/rooms", response_model=list[RoomOut])
def get_rooms(
    keyword: Optional[str] = Query(None, description="Tìm theo code hoặc name"),
    status: Optional[RoomStatus] = Query(None, description="Lọc theo trạng thái phòng"),
    min_capacity: Optional[int] = Query(
        None, ge=0, description="Sức chứa từ mức này trở lên"
    ),
):
    result = rooms

    if keyword:
        kw = keyword.lower()
        result = [
            r for r in result if kw in r["code"].lower() or kw in r["name"].lower()
        ]

    if status:
        result = [r for r in result if r["status"] == status.value]

    if min_capacity is not None:
        result = [r for r in result if r["capacity"] >= min_capacity]

    return result


@app.get("/rooms/{room_id}", response_model=RoomOut)
def get_room(room_id: int):
    return find_room_or_404(room_id)


@app.put("/rooms/{room_id}", response_model=RoomOut)
def update_room(room_id: int, room: RoomUpdate):
    existing = find_room_or_404(room_id)

    if is_code_trung(room.code, exclude_id=room_id):
        raise HTTPException(status_code=400, detail=f"code '{room.code}' đã tồn tại")

    existing.update(room.model_dump())
    return existing


@app.delete("/rooms/{room_id}", status_code=status.HTTP_200_OK)
def delete_room(room_id: int):
    room = find_room_or_404(room_id)
    rooms.remove(room)
    return {"message": f"Đã xóa phòng học id={room_id}"}


@app.post(
    "/room-bookings", response_model=RoomBookingOut, status_code=status.HTTP_201_CREATED
)
def create_room_booking(booking: RoomBookingCreate):
    global next_booking_id

    room = find_room_or_404(booking.room_id)

    if room["status"] != RoomStatus.AVAILABLE.value:
        raise HTTPException(
            status_code=400,
            detail=f"Phòng '{room['code']}' hiện không ở trạng thái AVAILABLE (đang: {room['status']})",
        )

    if booking.student_count > room["capacity"]:
        raise HTTPException(
            status_code=400,
            detail=f"student_count ({booking.student_count}) vượt quá capacity ({room['capacity']}) của phòng",
        )

    if is_lich_trung(booking.room_id, booking.date, booking.slot.value):
        raise HTTPException(
            status_code=400,
            detail=f"Phòng '{room['code']}' đã được đặt vào ngày {booking.date}, ca {booking.slot.value}",
        )

    new_booking = {"id": next_booking_id, **booking.model_dump()}
    room_bookings.append(new_booking)
    next_booking_id += 1
    return new_booking


@app.get("/room-bookings", response_model=list[RoomBookingOut])
def get_room_bookings():
    return room_bookings
