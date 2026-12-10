import animation_rig as rig


def test_default_rig_validates():
    r = rig.default_rig("hero")
    assert r.validate() == []


def test_default_rig_has_all_bones():
    r = rig.default_rig("hero")
    for name in rig.BONE_NAMES:
        assert name in r.bones


def test_rig_detects_unknown_parent():
    r = rig.Rig(character_id="x")
    r.bones["a"] = rig.Bone(name="a", parent="ghost")
    assert any("unknown parent" in e for e in r.validate())


def test_rig_detects_cycle():
    r = rig.Rig(character_id="x")
    r.bones["a"] = rig.Bone(name="a", parent="b")
    r.bones["b"] = rig.Bone(name="b", parent="a")
    assert any("cycle" in e for e in r.validate())


def test_attachment_validation():
    r = rig.default_rig("hero")
    r.attachments.append(rig.Attachment(slot="bogus", asset="x.png", bone="head"))
    assert any("unknown attachment slot" in e for e in r.validate())
    r2 = rig.default_rig("hero2")
    r2.attachments.append(rig.Attachment(slot="head", asset="", bone="head"))
    assert any("empty asset" in e for e in r2.validate())
    r3 = rig.default_rig("hero3")
    r3.attachments.append(rig.Attachment(slot="head", asset="x.png", bone="ghost"))
    assert any("unknown bone" in e for e in r3.validate())


def test_scene_graph_validates_character_rig():
    r = rig.default_rig("hero")
    scene = rig.SceneGraph(scene_id="s1")
    scene.nodes["cam"] = rig.SceneNode(id="cam", kind="camera")
    scene.nodes["hero"] = rig.SceneNode(id="hero", kind="character", rig_id="hero", children=["cam"])
    assert rig.validate_rigs_and_scene({"hero": r}, scene) == []


def test_scene_graph_missing_rig():
    scene = rig.SceneGraph(scene_id="s1")
    scene.nodes["hero"] = rig.SceneNode(id="hero", kind="character", rig_id="hero")
    errs = rig.validate_rigs_and_scene({}, scene)
    assert any("unknown rig" in e for e in errs)


def test_scene_graph_unknown_child():
    scene = rig.SceneGraph(scene_id="s1")
    scene.nodes["a"] = rig.SceneNode(id="a", kind="background", children=["ghost"])
    errs = scene.validate({})
    assert any("unknown child" in e for e in errs)


def test_mouth_timeline_nonempty():
    tl = rig.mouth_timeline("Halo dunia")
    assert len(tl) > 0
    assert all(shape in rig.MOUTH_SHAPES for _, shape in tl)


def test_mouth_timeline_empty():
    assert rig.mouth_timeline("") == []
