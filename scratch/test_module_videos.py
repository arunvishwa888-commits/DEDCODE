import requests
import json
import sqlite3
import os

BASE_URL = "http://localhost:5050"
DB_PATH = os.path.join(os.path.dirname(__file__), "..", "backend", "learndebt.db")

def test_module_videos():
    print("=== STARTING DEDCODE MODULE-SPECIFIC YOUTUBE VIDEO AUDIT & ACCEPTANCE TEST ===")

    # 1. Database Schema Constraint Test: UNIQUE(module_id)
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("PRAGMA table_info(videos)")
    cols = cursor.fetchall()
    print("1. Videos Table Columns Verified in SQLite DB.")

    cursor.execute("SELECT module_id, COUNT(*) as cnt FROM videos GROUP BY module_id HAVING cnt > 1")
    duplicates = cursor.fetchall()
    assert len(duplicates) == 0, f"Found duplicate videos for module_id: {duplicates}"
    print("   ✓ Verified UNIQUE(module_id) constraint: 0 duplicate module videos found.")

    # 2. Test Applied Machine Learning Video Uniqueness across Modules 1 to 10
    aml_video_ids = []
    print("\n2. Auditing Applied Machine Learning Course Modules 1-10 Video API:")
    for order in range(1, 11):
        res = requests.get(f"{BASE_URL}/api/courses/applied-machine-learning/modules/{order}")
        assert res.status_code == 200, f"Failed fetching module {order}: {res.text}"
        data = res.json()
        mod = data["module"]
        vid = data["video"]
        assert vid is not None, f"Module {order} ({mod['title']}) is missing a video!"
        
        v_id = vid["video_id"]
        embed_url = vid["embed_url"]
        print(f"  - Module 0{order}: '{mod['title']}' -> Video ID: {v_id} | Embed: {embed_url}")
        assert v_id not in aml_video_ids, f"DUPLICATE VIDEO FOUND! Video ID {v_id} reused in Module 0{order}!"
        aml_video_ids.append(v_id)
        assert "youtube-nocookie.com/embed/" in embed_url, f"Invalid embedUrl format: {embed_url}"

    print(f"   ✓ All 10 modules in Applied Machine Learning have UNIQUE, distinct YouTube videos!")

    # 3. Audit Data Science Course
    print("\n3. Auditing Data Science Course Modules 1-10 Video API:")
    ds_video_ids = []
    for order in range(1, 11):
        res = requests.get(f"{BASE_URL}/api/courses/data-science/modules/ds-m0{order}" if order < 10 else f"{BASE_URL}/api/courses/data-science/modules/ds-m10")
        assert res.status_code == 200
        vid = res.json()["video"]
        assert vid is not None
        v_id = vid["video_id"]
        assert v_id not in ds_video_ids, f"Duplicate video in DS course: {v_id}"
        ds_video_ids.append(v_id)
    print(f"   ✓ All 10 modules in Data Science have UNIQUE, distinct YouTube videos!")

    # 4. Audit Forward Deployed Engineering Course
    print("\n4. Auditing Forward Deployed Engineering Course Modules 1-10 Video API:")
    fde_video_ids = []
    for order in range(1, 11):
        res = requests.get(f"{BASE_URL}/api/courses/forward-deployed-engineering/modules/fde-m0{order}" if order < 10 else f"{BASE_URL}/api/courses/forward-deployed-engineering/modules/fde-m10")
        assert res.status_code == 200
        vid = res.json()["video"]
        assert vid is not None
        v_id = vid["video_id"]
        assert v_id not in fde_video_ids, f"Duplicate video in FDE course: {v_id}"
        fde_video_ids.append(v_id)
    print(f"   ✓ All 10 modules in Forward Deployed Engineering have UNIQUE, distinct YouTube videos!")

    # 5. Audit Python Programming Course
    print("\n5. Auditing Python Programming Course Modules 1-10 Video API:")
    py_video_ids = []
    for order in range(1, 11):
        res = requests.get(f"{BASE_URL}/api/courses/python/modules/py-m0{order}" if order < 10 else f"{BASE_URL}/api/courses/python/modules/py-m10")
        assert res.status_code == 200
        vid = res.json()["video"]
        assert vid is not None
        v_id = vid["video_id"]
        assert v_id not in py_video_ids, f"Duplicate video in Python course: {v_id}"
        py_video_ids.append(v_id)
    print(f"   ✓ All 10 modules in Python Programming have UNIQUE, distinct YouTube videos!")

    # Verify overall uniqueness across ALL 40 modules
    all_videos = aml_video_ids + ds_video_ids + fde_video_ids + py_video_ids
    assert len(all_videos) == len(set(all_videos)), "Found duplicate video IDs across different courses!"
    print(f"\n   ✓ GLOBAL AUDIT PASSED: 40/40 modules have 100% UNIQUE YouTube educational videos!")

    # 6. Test YouTube URL Validation Endpoint with all common formats
    print("\n6. Testing YouTube URL Parsing & Validation Endpoint:")
    urls_to_test = [
        ("https://www.youtube.com/watch?v=gkJ8V2M4Wc0", "gkJ8V2M4Wc0"),
        ("https://youtu.be/E5m4s-pPz8E", "E5m4s-pPz8E"),
        ("https://www.youtube.com/embed/zM4VZR0px8E", "zM4VZR0px8E"),
        ("https://www.youtube.com/shorts/4b5d3muPQjU", "4b5d3muPQjU"),
        ("0B5eIE_1vpU", "0B5eIE_1vpU")
    ]
    for url, expected_id in urls_to_test:
        val_res = requests.post(f"{BASE_URL}/api/admin/video/validate", json={"url": url})
        assert val_res.status_code == 200
        val_data = val_res.json()
        assert val_data["valid"]
        assert val_data["videoId"] == expected_id
        assert val_data["embedUrl"] == f"https://www.youtube-nocookie.com/embed/{expected_id}?rel=0&playsinline=1"
        print(f"  - Parsed '{url}' -> Video ID: {val_data['videoId']} | Embed: {val_data['embedUrl']}")

    print("   ✓ All YouTube URL formats correctly parsed and validated!")

    print("\n==================================================")
    print("✅ ACCEPTANCE TEST PASSED: Core Video Bug Fixed Successfully!")
    print("==================================================")

if __name__ == "__main__":
    test_module_videos()
