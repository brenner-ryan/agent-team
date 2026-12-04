from agent_team import config, lanes

NO, YES = False, True


def cfg_for(world, models, lanes_=None):
    lanes_ = lanes_ or {"f": ("free", world.echo, ""), "s": ("subscription", world.echo, ""), "p": ("paid", world.echo, "")}
    return config.load(str(world.write_config(lanes_, models)))


def test_free_before_subscription_before_paid(world):
    c = cfg_for(world, {"m": ("a", "free-draft", ["p", "s", "f"], YES, YES)})
    assert lanes.pick(c, "build", ["p", "s", "f"], out=set()) == ("f", "m")
    assert lanes.pick(c, "build", ["p", "s"], out=set()) == ("s", "m")
    assert lanes.pick(c, "build", ["p"], out=set()) == ("p", "m")


def test_out_and_tried_lanes_are_skipped_and_exhaustion_waits(world):
    c = cfg_for(world, {"m": ("a", "free-draft", ["f", "s"], YES, YES)})
    assert lanes.pick(c, "build", ["f", "s"], out={"f"}) == ("s", "m")
    assert lanes.pick(c, "build", ["f", "s"], tried=["f", "s"], out=set()) is None


def test_private_data_needs_a_model_stated_to_neither_retain_nor_train(world):
    # the class: every combination of the two facts, including "unknown" (None), not just the reported one
    for retains in (YES, NO, None):
        for trains in (YES, NO, None):
            c = cfg_for(world, {"m": ("a", "free-draft", ["f"], retains, trains)})
            got = lanes.pick(c, "build", ["f"], private=True, out=set())
            assert (got is not None) == (retains is NO and trains is NO), (retains, trains)


def test_private_skips_the_free_model_and_lands_on_the_clean_one(world):
    c = cfg_for(world, {"dirty": ("a", "free-draft", ["f"], YES, YES), "clean": ("b", "mid", ["s"], NO, NO)})
    assert lanes.pick(c, "build", ["f", "s"], private=True, out=set()) == ("s", "clean")
    assert lanes.pick(c, "build", ["f", "s"], private=False, out=set()) == ("f", "dirty")


def test_check_drops_the_author_family(world):
    c = cfg_for(world, {"m1": ("a", "mid", ["s"], NO, NO), "m2": ("b", "mid", ["s"], NO, NO)})
    assert lanes.pick(c, "check", ["s"], author_family="a", out=set()) == ("s", "m2")
    assert lanes.pick(c, "check", ["s"], author_family=None, out=set()) == ("s", "m1")
    only_a = cfg_for(world, {"m1": ("a", "mid", ["s"], NO, NO)})
    assert lanes.pick(only_a, "check", ["s"], author_family="a", out=set()) is None


def test_adversary_drops_the_author_model(world):
    c = cfg_for(world, {"m1": ("a", "frontier", ["p"], NO, NO), "m2": ("a", "frontier", ["p"], NO, NO)})
    assert lanes.pick(c, "adversary", ["p"], author_model="m1", out=set()) == ("p", "m2")


def test_every_lane_category_has_a_place_in_the_order(world):
    from agent_team import config as cfgmod
    import inspect
    src = inspect.getsource(cfgmod.load)
    for cat in lanes.CATEGORY_ORDER:
        assert f'"{cat}"' in src   # the validator and the order table list the same set
