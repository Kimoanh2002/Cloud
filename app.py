from flask import Flask, render_template, request, url_for, send_from_directory, flash
import boto3
import botocore
import os
from datetime import datetime, timedelta

app = Flask(__name__)
app.secret_key = os.getenv("FLASK_SECRET_KEY", "dev-secret")

UPLOAD_FOLDER = 'uploads'
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

# ===== AWS CONFIG =====
REGION_NAME = "ap-southeast-1"  # Singapore
# Đọc từ ENV để tránh hardcode
AWS_ACCESS_KEY_ID = os.getenv("AWS_ACCESS_KEY_ID")
AWS_SECRET_ACCESS_KEY = os.getenv("AWS_SECRET_ACCESS_KEY")
AWS_SESSION_TOKEN = os.getenv("AWS_SESSION_TOKEN")  # nếu dùng SSO/STS tạm thời
BUCKET_NAME = os.getenv("S3_BUCKET_NAME", "rekognition-demo-dusa")  # sửa đúng bucket

# Tạo session để boto3 tự dùng ENV/profile
session = boto3.Session(
    aws_access_key_id=AWS_ACCESS_KEY_ID,
    aws_secret_access_key=AWS_SECRET_ACCESS_KEY,
    aws_session_token=AWS_SESSION_TOKEN,
    region_name=REGION_NAME
)
rekognition = session.client('rekognition', region_name=REGION_NAME)
s3 = session.client('s3', region_name=REGION_NAME)

def create_presigned_url(bucket, key, expires_in=3600):
    """Tạo presigned URL để xem ảnh không cần public-read"""
    try:
        url = s3.generate_presigned_url(
            ClientMethod="get_object",
            Params={"Bucket": bucket, "Key": key},
            ExpiresIn=expires_in
        )
        return url
    except Exception:
        return None

@app.route("/", methods=["GET", "POST"])
def index():
    labels = []
    image_url = None

    if request.method == "POST":
        file = request.files.get("file")
        if not file or not file.filename:
            flash("Vui lòng chọn file ảnh hợp lệ.")
            return render_template("index.html", labels=labels, image_url=image_url)

        # Lưu local (để debug nếu cần)
        filepath = os.path.join(UPLOAD_FOLDER, file.filename)
        file.save(filepath)

        try:
            # 1) Upload lên S3 (không dùng ACL public)
            s3.upload_file(
                filepath,
                BUCKET_NAME,
                file.filename,
                ExtraArgs={"ContentType": file.mimetype}
            )

            # 2) Gọi Rekognition bằng S3Object
            response = rekognition.detect_labels(
                Image={'S3Object': {'Bucket': BUCKET_NAME, 'Name': file.filename}},
                MaxLabels=10
            )
            labels = response.get('Labels', [])

            # 3) Tạo presigned URL để hiển thị ảnh
            image_url = create_presigned_url(BUCKET_NAME, file.filename, expires_in=3600)
            if not image_url:
                flash("Không tạo được presigned URL cho ảnh.")

        except botocore.exceptions.ClientError as e:
            flash(f"Lỗi AWS: {e}")
        except Exception as e:
            flash(f"Lỗi khác: {e}")

    return render_template("index.html", labels=labels, image_url=image_url)

if __name__ == "__main__":
    app.run(debug=True)
