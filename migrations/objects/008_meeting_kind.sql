ALTER TABLE objects.objects
    DROP CONSTRAINT objects_object_kind_check;

ALTER TABLE objects.objects
    ADD CONSTRAINT objects_object_kind_check CHECK (
        object_kind IN (
            'person', 'organization', 'project', 'system', 'document', 'repository', 'meeting',
            'other'
        )
    ) NOT VALID;

ALTER TABLE objects.objects
    VALIDATE CONSTRAINT objects_object_kind_check;
