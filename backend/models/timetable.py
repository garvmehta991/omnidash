"""
Timetable data structure and schedule constants.
Matches the academic timetable exactly.
"""

from typing import Dict, List, Any, Optional

DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]

TIME_SLOTS = [
    {
        "slot_id": "slot-0",
        "time": "08:00",
        "full_time": "08:00-08:55",
        "start_minutes": 8 * 60,
        "end_minutes": 8 * 60 + 55,
    },
    {
        "slot_id": "slot-1",
        "time": "09:00",
        "full_time": "09:00-09:55",
        "start_minutes": 9 * 60,
        "end_minutes": 9 * 60 + 55,
    },
    {
        "slot_id": "slot-2",
        "time": "10:00",
        "full_time": "10:00-10:55",
        "start_minutes": 10 * 60,
        "end_minutes": 10 * 60 + 55,
    },
    {
        "slot_id": "slot-3",
        "time": "11:05",
        "full_time": "11:05-12:00",
        "start_minutes": 11 * 60 + 5,
        "end_minutes": 12 * 60,
    },
    {
        "slot_id": "slot-4",
        "time": "12:05",
        "full_time": "12:05-13:00",
        "start_minutes": 12 * 60 + 5,
        "end_minutes": 13 * 60,
    },
    {
        "slot_id": "slot-5",
        "time": "13:00",
        "full_time": "13:00-14:00",
        "start_minutes": 13 * 60,
        "end_minutes": 14 * 60,
        "is_lunch": True,
    },
    {
        "slot_id": "slot-6",
        "time": "14:00",
        "full_time": "14:00-14:55",
        "start_minutes": 14 * 60,
        "end_minutes": 14 * 60 + 55,
    },
    {
        "slot_id": "slot-7",
        "time": "15:00",
        "full_time": "15:00-15:55",
        "start_minutes": 15 * 60,
        "end_minutes": 15 * 60 + 55,
    },
    {
        "slot_id": "slot-8",
        "time": "16:00",
        "full_time": "16:00-17:00",
        "start_minutes": 16 * 60,
        "end_minutes": 17 * 60,
    },
    {
        "slot_id": "slot-9",
        "time": "17:00",
        "full_time": "17:00-18:00",
        "start_minutes": 17 * 60,
        "end_minutes": 18 * 60,
    },
]

# Raw table rows by slot index matching the prompt verbatim
RAW_SCHEDULE: List[Dict[str, str]] = [
    # 08:00-08:55
    {
        "Monday": "L MSO-103 Batch 1, Amit Upadhyay, GB-202",
        "Tuesday": "L HSS-210 Batch 1, Ram Manohar Singh, GB-005",
        "Wednesday": "L MSO-103 Batch 1, Amit Upadhyay, GB-202",
        "Thursday": "L HSS-210 Batch 1, Ram Manohar Singh, GB-005",
        "Friday": "T MSO-103 Batch 1, Amit Upadhyay, GB-202",
    },
    # 09:00-09:55
    {
        "Monday": "T MAB-103, 25CS2, Arbaz Khan, APJ AKB-404",
        "Tuesday": "—",
        "Wednesday": "—",
        "Thursday": "—",
        "Friday": "T HSS-210 Batch 1, Ram Manohar Singh, GB-005",
    },
    # 10:00-10:55
    {
        "Monday": "L MAB-103 Batch 1, 25CS1/25CS2/25CS3/25CS4, Arbaz Khan, APJ AKB-407",
        "Tuesday": "L MSI-101 Batch 2, 25CS1/25CS2/25CS3/25CS4, Prachi Jain/Eshan Bhatt/Rajat Agrawal/Manu Kumar Gupta/Jogendra Kumar Nayak, APJ AKB-507",
        "Wednesday": "L MAB-103 Batch 1, 25CS1/25CS2/25CS3/25CS4, Arbaz Khan, APJ AKB-407",
        "Thursday": "L MSI-101 Batch 2, 25CS1/25CS2/25CS3/25CS4, Prachi Jain/Eshan Bhatt/Rajat Agrawal/Manu Kumar Gupta/Jogendra Kumar Nayak, APJ AKB-507",
        "Friday": "L MSI-101 Batch 2, 25CS1/25CS2/25CS3/25CS4, Prachi Jain/Eshan Bhatt/Rajat Agrawal/Manu Kumar Gupta/Jogendra Kumar Nayak, APJ AKB-507",
    },
    # 11:05-12:00
    {
        "Monday": "L CSC-203 Batch 1, 25CS1/25CS2/25CS3/25CS4, Neetesh Kumar, APJ AKB-407",
        "Tuesday": "L CSC-201 Batch 1, 25CS1/25CS2/25CS3/25CS4, P. Sateesh Kumar, APJ AKB-405",
        "Wednesday": "L CSC-203 Batch 1, 25CS1/25CS2/25CS3/25CS4, Neetesh Kumar, APJ AKB-407",
        "Thursday": "L MAB-103 Batch 1, 25CS1/25CS2/25CS3/25CS4, Arbaz Khan, APJ AKB-407",
        "Friday": "L CSC-203 Batch 1, 25CS1/25CS2/25CS3/25CS4, Neetesh Kumar, APJ AKB-407",
    },
    # 12:05-13:00
    {
        "Monday": "—",
        "Tuesday": "—",
        "Wednesday": "L CSC-201 Batch 1, 25CS1/25CS2/25CS3/25CS4, P. Sateesh Kumar, APJ AKB-405",
        "Thursday": "—",
        "Friday": "L CSC-201 Batch 1, 25CS1/25CS2/25CS3/25CS4, P. Sateesh Kumar, APJ AKB-405",
    },
    # 13:00-14:00 (LUNCH)
    {
        "Monday": "LUNCH",
        "Tuesday": "LUNCH",
        "Wednesday": "LUNCH",
        "Thursday": "LUNCH",
        "Friday": "LUNCH",
    },
    # 14:00-14:55
    {
        "Monday": "—",
        "Tuesday": "P CST-107 Batch 1, Sugata Gangopadhyay",
        "Wednesday": "—",
        "Thursday": "—",
        "Friday": "—",
    },
    # 15:00-15:55
    {
        "Monday": "—",
        "Tuesday": "P CST-107 Batch 1, Sugata Gangopadhyay",
        "Wednesday": "T CSC-201, 25CS2/25CS4, P. Sateesh Kumar, APJ AKB-406",
        "Thursday": "—",
        "Friday": "T CSC-203, 25CS2/25CS4, Neetesh Kumar, APJ AKB-406",
    },
    # 16:00-17:00
    {
        "Monday": "—",
        "Tuesday": "P CST-107 Batch 1, Sugata Gangopadhyay",
        "Wednesday": "—",
        "Thursday": "—",
        "Friday": "—",
    },
    # 17:00-18:00
    {
        "Monday": "—",
        "Tuesday": "P CST-107 Batch 1, Sugata Gangopadhyay",
        "Wednesday": "—",
        "Thursday": "—",
        "Friday": "—",
    },
]


def parse_cell(raw_text: str) -> Dict[str, Any]:
    """
    Parses a timetable cell into structured presentation components.
    Type: 'L' (Lecture), 'T' (Tutorial), 'P' (Practical), 'LUNCH', or 'EMPTY'.
    """
    text = raw_text.strip()
    if text == "LUNCH":
        return {
            "type": "LUNCH",
            "type_label": "Lunch",
            "raw": text,
            "course": "LUNCH BREAK",
            "details": "13:00 - 14:00",
            "instructor": "",
            "room": "",
            "badge_color": "lunch",
        }
    if not text or text in ("—", "-", "--"):
        return {
            "type": "EMPTY",
            "type_label": "",
            "raw": "—",
            "course": "",
            "details": "",
            "instructor": "",
            "room": "",
            "badge_color": "empty",
        }

    # Format: Type Course [Batch], [Students], [Instructor], [Room]
    # Examples:
    # "L MSO-103 Batch 1, Amit Upadhyay, GB-202"
    # "P CST-107 Batch 1, Sugata Gangopadhyay"
    # "T MAB-103, 25CS2, Arbaz Khan, APJ AKB-404"
    cell_type = "OTHER"
    badge_color = "other"

    if text.startswith("L "):
        cell_type = "L"
        badge_color = "lecture"
    elif text.startswith("T "):
        cell_type = "T"
        badge_color = "tutorial"
    elif text.startswith("P "):
        cell_type = "P"
        badge_color = "practical"

    # Split by comma
    parts = [p.strip() for p in text.split(",")]
    first_part = parts[0]  # e.g. "L MSO-103 Batch 1" or "T MAB-103"
    
    # Extract ONLY the course code (e.g. MSO-103, HSS-210, MAB-103, CST-107)
    course_tokens = first_part.split()
    if len(course_tokens) >= 2:
        course_code = course_tokens[1].strip()
    else:
        course_code = first_part

    # Extract room if present (e.g. GB-202, APJ AKB-407)
    room = ""
    if len(parts) >= 2:
        last_part = parts[-1]
        if any(prefix in last_part for prefix in ["GB-", "APJ", "AKB", "Room", "Lab", "LH"]):
            room = last_part
    
    return {
        "type": cell_type,
        "type_label": cell_type,
        "raw": text,
        "course": course_code,
        "batches": "",       # completely removed as requested
        "instructor": "",    # completely removed as requested
        "room": room,
        "badge_color": badge_color,
    }


_CACHED_TIMETABLE_GRID: Optional[List[Dict[str, Any]]] = None


def get_full_timetable() -> List[Dict[str, Any]]:
    """Returns the full timetable matrix with pre-parsed cells and slot times (memoized)."""
    global _CACHED_TIMETABLE_GRID
    if _CACHED_TIMETABLE_GRID is not None:
        return _CACHED_TIMETABLE_GRID

    grid = []
    for idx, slot_info in enumerate(TIME_SLOTS):
        day_cells = {}
        raw_row = RAW_SCHEDULE[idx]
        for day in DAYS:
            raw_content = raw_row.get(day, "—")
            day_cells[day] = parse_cell(raw_content)
        
        grid.append({
            "slot": slot_info,
            "cells": day_cells,
        })
    _CACHED_TIMETABLE_GRID = grid
    return _CACHED_TIMETABLE_GRID
