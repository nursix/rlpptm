# Database upgrade script
#
# RLPPTM Template Version 1.22.0 => 1.22.1
#
# Run after code upgrade like:
# edenctl run applications/eden/modules/templates/RLPPTM/upgrade/1.22.0-1.22.1.py
#
import sys
import datetime

from core import S3Duplicate

# Override auth (disables all permission checks)
auth.override = True

# Initialize failed-flag
failed = False

# Info
def info(msg):
    sys.stderr.write("%s" % msg)
    sys.stderr.flush()
def infoln(msg):
    sys.stderr.write("%s\n" % msg)
    sys.stderr.flush()

# Load models for tables
stable = s3db.cms_series
ptable = s3db.cms_post
atable = s3db.cms_announcement
ltable = s3db.cms_post_role
altable = s3db.cms_announcement_role

# Paths
IMPORT_XSLT_FOLDER = os.path.join(request.folder, "static", "formats", "s3csv")
TEMPLATE_FOLDER = os.path.join(request.folder, "modules", "templates", "RLPPTM")

settings.base.debug = True

# -----------------------------------------------------------------------------
# Migrate announcements
#
if not failed:
    info("Migrate announcements...")

    priorities = {1:3, 2:2, 3:1}

    # Check if cms_series "Announcements" exists
    query = (stable.name == "Announcements") & \
            (stable.deleted == False)
    series = db(query).select(stable.id, limitby=(0, 1)).first()

    if series:
        # Get all posts in this series for which there is no corresponding
        # entry in cms_announcement
        left = atable.on(atable.uuid == ptable.uuid)
        query = (ptable.series_id == series.id) & \
                (ptable.deleted == False) & \
                (atable.id == None)
        posts = db(query).select(ptable.id,
                                 ptable.uuid,
                                 ptable.name,
                                 ptable.body,
                                 ptable.date,
                                 ptable.priority,
                                 ptable.expired,
                                 ptable.created_on,
                                 ptable.created_by,
                                 ptable.modified_on,
                                 ptable.modified_by,
                                 left = left,
                                 )

        if posts:
            # Look up all post_role links
            role_links = {}
            post_ids = {row.id for row in posts}
            query = (ltable.post_id.belongs(post_ids)) & \
                    (ltable.deleted == False)
            links = db(query).select(ltable.post_id, ltable.group_id)
            for link in links:
                post_id = link.post_id
                if post_id in role_links:
                    roles = role_links[post_id]
                else:
                    roles = role_links[post_id] = set()

            # Generate new announcement entries
            migrated = 0
            for post in posts:
                record = {"uuid": post.uuid,
                          "title": post.name,
                          "message": post.body,
                          "date": post.date,
                          "priority": priorities.get(post.priority, 3),
                          "obsolete": post.expired,
                          "created_on": post.created_on,
                          "created_by": post.created_by,
                          "modified_on": post.modified_on,
                          "modified_by": post.modified_by,
                          }
                announcement_id = atable.insert(**record)
                migrated += 1
                roles = role_links.get(post.id)
                if announcement_id and roles:
                    for group_id in roles:
                        altable.insert(announcement_id = announcement_id,
                                       group_id = group_id,
                                       )
                info("+")

            # Delete all obsolete role links
            join = ptable.on((ptable.series_id == series.id) & \
                             (ptable.id == ltable.post_id))
            obsolete_links = db(ltable.id > 0)._select(ltable.id, join=join)
            db(ltable.id.belongs(obsolete_links)).delete()

            # Delete all posts in the announcement series
            db(ptable.series_id == series.id).delete()

        # Delete the announcement series
        series.delete_record()

        infoln("...done (%s records migrated)" % migrated)
    else:
        infoln("...no announcement series found [SKIP]")

# -----------------------------------------------------------------------------
# Finishing up
#
if failed:
    db.rollback()
    infoln("UPGRADE FAILED - Action rolled back.")
else:
    db.commit()
    infoln("UPGRADE SUCCESSFUL.")

# END =========================================================================
