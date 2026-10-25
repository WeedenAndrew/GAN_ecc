import mycode


def test_all_plants():
    for f in (mycode.plant_deprecation, mycode.plant_pending, mycode.plant_future, mycode.plant_userwarning_subclass,
              mycode.plant_removed_in, mycode.plant_dependency, mycode.plant_from_import_machinery,
              mycode.plant_not_a_deprecation):
        f()
