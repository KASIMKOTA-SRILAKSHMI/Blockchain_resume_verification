# resumes/management/commands/recompute_resume_hashes.py
from django.core.management.base import BaseCommand
from userapp.models import Resume

class Command(BaseCommand):
    help = "Recompute field_hashes, resume_hash, local_hash and canonical_json for all resumes"

    def handle(self, *args, **options):
        qs = Resume.objects.all()
        total = qs.count()
        self.stdout.write(f"Recomputing hashes for {total} resumes...")
        for i, r in enumerate(qs, 1):
            r.recompute_hashes()
            r.save(update_fields=["field_hashes", "resume_hash", "local_hash", "canonical_json"])
            self.stdout.write(f"[{i}/{total}] id={r.id} resume_hash={r.resume_hash}")
        self.stdout.write("Done.")
