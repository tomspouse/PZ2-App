"""Business details printed on invoices. >>> JOHN: fill these in. <<<"""

SELLER = {
    "name": "Pumzika-Tu",
    "address": "Shimba Hills, Kwale County, Kenya",
    "phone": "TODO phone",
    "email": "TODO email",
    "kra_pin": "TODO KRA PIN",
}

# Optional email of the pro-forma to the Duty Director. Leave HOST empty
# to disable (the Approvals screen is the primary channel either way).
SMTP = {
    "host": "",          # e.g. "smtp.gmail.com"
    "port": 587,
    "user": "",          # the sending address
    "password": "",      # a Gmail app password, not the account password
}
