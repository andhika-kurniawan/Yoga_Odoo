from datetime import datetime, time, timedelta
import pytz
from odoo import fields, models, _
from odoo.exceptions import UserError, ValidationError


class YogaScheduleGeneratorWizard(models.TransientModel):
    _name = "yoga.schedule.generator.wizard"
    _description = "Wizard Generator Jadwal Kelas Berulang (Recurring)"

    class_type_id = fields.Many2one(
        comodel_name="yoga.class.type",
        string="Jenis Kelas",
        required=True,
    )
    room_id = fields.Many2one(
        comodel_name="yoga.studio.room",
        string="Ruangan Studio",
        required=True,
    )
    instructor_id = fields.Many2one(
        comodel_name="hr.employee",
        string="Instruktur Utama",
        required=True,
        domain="[('is_yoga_instructor', '=', True)]",
    )
    date_start = fields.Date(
        string="Dari Tanggal",
        required=True,
        default=fields.Date.context_today,
    )
    date_end = fields.Date(
        string="Sampai Tanggal",
        required=True,
        default=lambda self: fields.Date.context_today(self) + timedelta(days=28),
    )
    start_hour = fields.Float(
        string="Jam Mulai (WIB/Lokal)",
        required=True,
        default=8.0,
        help="Format desimal jam, misal 8.5 untuk 08:30, 17.0 untuk 17:00.",
    )
    auto_open = fields.Boolean(
        string="Langsung Buka untuk Booking",
        default=True,
        help="Jika dicentang, status sesi langsung menjadi 'Open for Booking'.",
    )
    skip_conflicts = fields.Boolean(
        string="Lewati Jika Bentrok",
        default=False,
        help="Jika dicentang, tanggal yang bentrok dilewati tanpa membatalkan seluruh pembuatan jadwal.",
    )

    # Hari dalam seminggu (0=Senin .. 6=Minggu)
    mon = fields.Boolean(string="Senin", default=True)
    tue = fields.Boolean(string="Selasa", default=False)
    wed = fields.Boolean(string="Rabu", default=True)
    thu = fields.Boolean(string="Kamis", default=False)
    fri = fields.Boolean(string="Jumat", default=True)
    sat = fields.Boolean(string="Sabtu", default=False)
    sun = fields.Boolean(string="Minggu", default=False)

    def action_generate_sessions(self):
        self.ensure_one()
        if self.date_end < self.date_start:
            raise UserError(_("Tanggal akhir tidak boleh lebih kecil dari tanggal mulai."))
        if not (0.0 <= self.start_hour < 24.0):
            raise UserError(_("Jam mulai harus berada di antara 00:00 (0.0) dan 23:59 (23.98)."))

        selected_weekdays = set()
        for idx, flag in enumerate([self.mon, self.tue, self.wed, self.thu, self.fri, self.sat, self.sun]):
            if flag:
                selected_weekdays.add(idx)

        if not selected_weekdays:
            raise UserError(_("Pilih minimal satu hari dalam seminggu."))

        user_tz_name = self.env.user.tz or "Asia/Jakarta"
        user_tz = pytz.timezone(user_tz_name)

        hour_int = int(self.start_hour)
        minute_int = int(round((self.start_hour - hour_int) * 60))
        if minute_int >= 60:
            hour_int += 1
            minute_int = 0
        local_time = time(hour=hour_int, minute=minute_int)
        duration_mins = self.class_type_id.duration_minutes or 60

        created_sessions = self.env["yoga.class.session"]
        current_date = self.date_start
        while current_date <= self.date_end:
            if current_date.weekday() in selected_weekdays:
                local_dt = user_tz.localize(datetime.combine(current_date, local_time))
                utc_start = local_dt.astimezone(pytz.UTC).replace(tzinfo=None)
                utc_end = utc_start + timedelta(minutes=duration_mins)

                vals = {
                    "class_type_id": self.class_type_id.id,
                    "room_id": self.room_id.id,
                    "instructor_id": self.instructor_id.id,
                    "start_datetime": utc_start,
                    "end_datetime": utc_end,
                    "max_capacity": self.room_id.max_capacity,
                    "state": "open" if self.auto_open else "draft",
                }
                try:
                    with self.env.cr.savepoint():
                        created_sessions |= self.env["yoga.class.session"].create(vals)
                except ValidationError:
                    if not self.skip_conflicts:
                        raise
            current_date += timedelta(days=1)

        if not created_sessions:
            raise UserError(_("Tidak ada sesi baru yang dibuat pada rentang tanggal tersebut."))

        return {
            "name": _("Jadwal Kelas Ter-generate"),
            "type": "ir.actions.act_window",
            "res_model": "yoga.class.session",
            "view_mode": "list,calendar,form",
            "domain": [("id", "in", created_sessions.ids)],
        }
