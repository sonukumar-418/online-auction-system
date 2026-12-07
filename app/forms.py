from datetime import datetime, timedelta
from flask_wtf import FlaskForm
from flask_wtf.file import FileAllowed, FileField
from wtforms import DecimalField, EmailField, PasswordField, SelectField, StringField, SubmitField, TextAreaField
from wtforms.validators import DataRequired, Email, EqualTo, Length, NumberRange


class LoginForm(FlaskForm):
    email = EmailField("Email", validators=[DataRequired(), Email()])
    password = PasswordField("Password", validators=[DataRequired()])
    submit = SubmitField("Sign in")


class PasswordResetRequestForm(FlaskForm):
    email = EmailField("Email", validators=[DataRequired(), Email()])
    submit = SubmitField("Send reset link")


class PasswordResetForm(FlaskForm):
    password = PasswordField("New password", validators=[DataRequired(), Length(min=6)])
    confirm_password = PasswordField("Confirm password", validators=[DataRequired(), EqualTo("password")])
    submit = SubmitField("Reset password")


class RegisterForm(FlaskForm):
    name = StringField("Full name", validators=[DataRequired(), Length(min=2, max=120)])
    email = EmailField("Email", validators=[DataRequired(), Email()])
    password = PasswordField("Password", validators=[DataRequired(), Length(min=6)])
    confirm_password = PasswordField("Confirm password", validators=[DataRequired(), EqualTo("password")])
    role = SelectField("Account type", choices=[("buyer", "Buyer"), ("seller", "Seller")])
    submit = SubmitField("Create account")


class AuctionForm(FlaskForm):
    title = StringField("Title", validators=[DataRequired(), Length(max=180)])
    category = SelectField("Category", choices=[("Art", "Art"), ("Electronics", "Electronics"), ("Collectibles", "Collectibles"), ("Vehicles", "Vehicles"), ("Luxury", "Luxury")])
    description = TextAreaField("Description", validators=[DataRequired(), Length(min=20)])
    image_url = StringField("Image URL")
    image_file = FileField("Upload product image", validators=[FileAllowed(["jpg", "jpeg", "png", "webp", "gif"], "Images only.")])
    starting_price = DecimalField("Starting price", validators=[DataRequired(), NumberRange(min=1)])
    reserve_price = DecimalField("Reserve price", validators=[DataRequired(), NumberRange(min=1)])
    starts_at = StringField("Start date/time", default=datetime.utcnow().strftime("%Y-%m-%dT%H:%M"), validators=[DataRequired()])
    ends_at = StringField("End date/time", default=(datetime.utcnow() + timedelta(days=3)).strftime("%Y-%m-%dT%H:%M"), validators=[DataRequired()])
    status = SelectField("Auction status", choices=[("scheduled", "Scheduled/Automatic"), ("draft", "Draft")])
    submit = SubmitField("Save auction")


class ProfileForm(FlaskForm):
    name = StringField("Full name", validators=[DataRequired(), Length(max=120)])
    phone = StringField("Phone", validators=[Length(max=40)])
    address = TextAreaField("Address", validators=[Length(max=300)])
    submit = SubmitField("Update profile")
