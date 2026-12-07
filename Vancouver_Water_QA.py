import arcpy
import os

project_folder = os.path.dirname(os.path.abspath(__file__))

gdb = os.path.join(
    project_folder,
    "Vancouver_Water_QA_Final.gdb"
)

feature_dataset = os.path.join(
    gdb,
    "Kitsilano_Water_Final"
)

# Layer name : critical fields
qa_layers = {
    "Control_Kitsilano_Final": [
        "SUBSYSTEM", "SIZE", "OPEN_IND"
    ],

    "Hydrants_Kitsilano_Final": [
        "ID", "INSTDATE1", "ACTIVE", "STATUS"
    ],

    "Distribution_Kitsilano_Final": [
        "diameter_mm", "installation_date", "material"
    ],

    "Abandoned_Kitsilano_Final": [
        "DIAMETER_M", "INSTALLATI", "MATERIAL"
    ],

    "Transmission_Kitsilano_Final": [
        "DIAMETER_M", "INSTALLATI", "MATERIAL"
    ],

    "Pressure_Kitsilano_Final": [
        "PRESSURE_Z"
    ]
}


def is_missing(value):
    if value is None:
        return True

    if isinstance(value, str) and value.strip() == "":
        return True

    return False


summary_table = os.path.join(gdb, "QA_Automated_Summary_Py")

# Delete old version if it exists
if arcpy.Exists(summary_table):
    arcpy.management.Delete(summary_table)

# Create table
arcpy.management.CreateTable(gdb, "QA_Automated_Summary_Py")

arcpy.management.AddField(summary_table, "Layer_Name", "TEXT", field_length=100)
arcpy.management.AddField(summary_table, "Feature_Count", "LONG")
arcpy.management.AddField(summary_table, "Missing_Attributes", "LONG")
arcpy.management.AddField(summary_table, "Geometry_Errors", "LONG")


with arcpy.da.InsertCursor(
    summary_table,
    ["Layer_Name", "Feature_Count", "Missing_Attributes", "Geometry_Errors"]
) as insert_cursor:
        
    for layer_name, fields in qa_layers.items():

        source = os.path.join(
           feature_dataset,
           layer_name
        )

        # Feature count
        feature_count = int(
            arcpy.management.GetCount(source)[0]
        )

        # Missing attributes
        missing_count = 0

        with arcpy.da.SearchCursor(source, fields) as cursor:
            for row in cursor:
                if any(
                    value is None or
                    (isinstance(value, str) and value.strip() == "")
                    for value in row
                ):
                    missing_count += 1

        # Geometry errors
        geom_table = arcpy.CreateUniqueName(
            f"{layer_name}_GeometryCheck_Py",
            gdb
        )

        arcpy.management.CheckGeometry(
            source,
            geom_table
        )

        geometry_errors = int(
            arcpy.management.GetCount(geom_table)[0]
        )
    

        # Write summary row
        insert_cursor.insertRow([
            layer_name,
            feature_count,
            missing_count,
            geometry_errors
        ])

        print(
            layer_name,
            feature_count,
            missing_count,
            geometry_errors
        )

print("Automated QA summary Py complete.")
duplicate_results = {}

for layer_name in qa_layers:

    source = os.path.join(
        feature_dataset,
        layer_name
    )

    out_table = arcpy.CreateUniqueName(
        f"{layer_name}_Duplicates_Py",
        gdb
    )

    arcpy.management.FindIdentical(
        source,
        out_table,
        ["Shape"],
        output_record_option="ONLY_DUPLICATES"
    )

    # Count actual extra duplicate features
    group_counts = {}

    with arcpy.da.SearchCursor(out_table, ["FEAT_SEQ"]) as cursor:
        for row in cursor:
            seq = row[0]
            group_counts[seq] = group_counts.get(seq, 0) + 1

    duplicate_count = sum(
        count - 1
        for count in group_counts.values()
    )

    duplicate_results[layer_name] = duplicate_count

    print(layer_name, ":", duplicate_count, "duplicate feature(s)")

if "Duplicate_Features" not in [f.name for f in arcpy.ListFields(summary_table)]:
    arcpy.management.AddField(
        summary_table,
        "Duplicate_Features",
        "LONG"
    )        

with arcpy.da.UpdateCursor(
    summary_table,
    ["Layer_Name", "Duplicate_Features"]
) as cursor:

    for row in cursor:
        layer_name = row[0]

        row[1] = duplicate_results.get(layer_name, 0)

        cursor.updateRow(row)

# Add fields if they do not already exist
existing_fields = [f.name for f in arcpy.ListFields(summary_table)]

if "QA_Result" not in existing_fields:
    arcpy.management.AddField(
        summary_table,
        "QA_Result",
        "TEXT",
        field_length=30
    )

if "Notes" not in existing_fields:
    arcpy.management.AddField(
        summary_table,
        "Notes",
        "TEXT",
        field_length=255
    )


with arcpy.da.UpdateCursor(
    summary_table,
    [
        "Missing_Attributes",
        "Geometry_Errors",
        "Duplicate_Features",
        "QA_Result",
        "Notes"
    ]
) as cursor:

    for row in cursor:

        missing = row[0]
        geometry = row[1]
        duplicates = row[2]

        notes = []

        if missing > 0:
            notes.append(f"{missing} missing attribute feature(s)")

        if geometry > 0:
            notes.append(f"{geometry} geometry error(s)")

        if duplicates > 0:
            notes.append(f"{duplicates} duplicate feature(s)")

        if notes:
            row[3] = "Review Required"
            row[4] = "; ".join(notes)
        else:
            row[3] = "OK"
            row[4] = "No baseline QA issues detected"

        cursor.updateRow(row)

print("QA result and notes updated.") 
arcpy.SetParameterAsText(0, summary_table)       

