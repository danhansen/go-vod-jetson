# AVC MVC timestamp qualification

The valid 12-pair AVC MVC fixture was submitted through libnvmpi with timestamp copying enabled. Each access unit was split at the dependent-view type-20 NAL, retaining all original bytes. Base and dependent chunks carried unique input timestamps, calculated as 1000 + 19 × frame + 257 × view. The program wrote each returned picture using its output ordinal and timestamp.

All 24 raw pictures matched the corresponding left and right JM references exactly. The hardware delivered pictures in left/right pairs, but emitted the 24 supplied timestamps in numerical order. The first right picture carried 1019 (the next left input) instead of 1257. A decoder cannot use this timestamp field to assign view identity reliably. Inferring the eye from output position also has no documented guarantee across reorder, seek, and missing pictures.
