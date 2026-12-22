import stack_modules as m


def test_operation_ids_are_unique():
    ids = [m.log_operation(OP_TYPE="TEST", STATUS="PROCESSING") for _ in range(2000)]

    assert None not in ids
    assert len(set(ids)) == 2000