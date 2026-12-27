"""Periksa waktu kontak properti dan kontinuitas pose jari pada 24 fps."""

from math import ceil, cos, dist, sin

from actors import blend_fingers
from film import actor, score, shot_plan
from natural import phone_cue
from performance import coffee, harun, nisa
from story import DURATION, FPS


def check():
    _, a, _ = score()
    place = a[16] - 0.32
    parked = nisa(place, a)
    previous = {}
    for i in range(DURATION * FPS):
        t = i / FPS
        person = nisa(t, a)
        if t <= place:
            assert person.grip == 1
            x, y = person.device
            # Inverse projection of the middle finger's proximal joint into the phone plane.
            u, v = blend_fingers(False, person)[1][1]
            c, s = cos(person.angle), sin(person.angle)
            dx = person.wrist[0] + 0.96 * u * c - 0.94 * v * s - x
            dy = (person.wrist[1] + 0.96 * u * s + 0.94 * v * c - y) / person.depth
            c, s = cos(person.roll), sin(person.roll)
            assert -32 < dx * c + dy * s < 32 and -94 < dy * c - dx * s < 30
        else:
            assert person.device == parked.device
            assert person.depth == parked.depth and person.roll == parked.roll
        if t > place + 0.57:
            assert person.grip == 0
        cup = coffee(t, a)
        father = harun(t, a)
        if cup[1] < 579:
            assert father.grip == 1 and dist(father.wrist, (cup[0] - 127, cup[1] - 39)) < 1e-5
        for man, pose in enumerate([person, father]):
            assert pose.grip + pose.point + pose.two + pose.opening <= 1.00001
            joints = blend_fingers(man, pose)
            for finger in joints:
                assert all(dist(finger[k], finger[k + 1]) > 1 for k in range(3))
            if man in previous:
                assert dist(previous[man].wrist, pose.wrist) < 22
            previous[man] = pose
    print("Kontak HP dan cangkir serta gerak pergelangan lulus di", i + 1, "frame.")


def check_camera_beats():
    rows, anchors, _ = score()
    timeline = shot_plan(natural=True)
    complaint = timeline[9]
    assert anchors[12] < complaint[1] < rows[12]['end']

    phone = phone_cue(anchors)
    insert, reaction = timeline[11:13]
    cut_time = ceil(reaction[1]*FPS)/FPS
    assert insert[0] == 'insert_phone' and insert[2] == reaction[1]
    assert phone.execution < cut_time < anchors[16]
    landing = actor(phone.contact, False, natural=True, sample_only=True)
    look = actor(cut_time, False, natural=True, sample_only=True)
    assert look['pose'].grip < landing['pose'].grip and look['gaze'] > landing['gaze'] + .3
    assert look['down'] < landing['down']

    kind, start, end, *_ = timeline[-1]
    assert kind == 'two_shot' and start < anchors[24] < anchors[25] < anchors[26] < end == DURATION
    print("Kamera lulus: reaksi atas keluhan, tatapan setelah HP mendarat, dan penutup satu shot.")


if __name__ == "__main__":
    check()
    check_camera_beats()
