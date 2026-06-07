# StartHack Backend

FastAPI backend for uploading photo `.zip` files, sending them to an external OBJ processor, and temporarily serving the generated `.obj` file.

## What It Does

- Accepts `.zip` uploads.
- Uploads the zip file to Google Cloud Storage.
- Generates a signed download URL for the processor service.
- Sends the zip URL to the external OBJ processor.
- Saves the returned `.obj` file temporarily.
- Provides a download endpoint for the generated `.obj`.
- Exposes the processing status and latest available `.obj`.
- Allows only one `/process-zip` job at a time.

## Tech Stack

- Python
- FastAPI
- Uvicorn
- Google Cloud Storage
- Docker
- Railway

## Project Structure

```text
.
├── main.py
├── requirements.txt
├── Dockerfile
├── .dockerignore
├── .gitignore
└── services/
    ├── config.py
    ├── gcs_service.py
    ├── logging_config.py
    ├── obj_processor_service.py
    └── photo_zip_service.py
```

## Environment Variables

Create a local `.env` file:

```env
GOOGLE_CLOUD_STORAGE_BUCKET_NAME=your-bucket-name
GOOGLE_CLOUD_PROJECT_ID=your-google-project-id
OBJ_PROCESSOR_URL=https://your-processor-service-url
GOOGLE_APPLICATION_CREDENTIALS=C:\path\to\your\google-service-account.json
LOG_LEVEL=INFO
OBJ_OUTPUT_DIR=/tmp/f
CORS_ORIGINS=*
```

For Railway, do not use the local Windows path in `GOOGLE_APPLICATION_CREDENTIALS`. Instead, add the full service account JSON as:

```env
GOOGLE_APPLICATION_CREDENTIALS_JSON={"type":"service_account",...}
```

Required Railway variables:

```env
GOOGLE_CLOUD_STORAGE_BUCKET_NAME=your-bucket-name
GOOGLE_CLOUD_PROJECT_ID=your-google-project-id
OBJ_PROCESSOR_URL=https://your-processor-service-url
GOOGLE_APPLICATION_CREDENTIALS_JSON={"type":"service_account",...}
LOG_LEVEL=INFO
OBJ_OUTPUT_DIR=/tmp/f
```

`OBJ_OUTPUT_DIR` is optional. If it is not set, the app uses `/tmp/f`.

## Local Setup

Create and activate a virtual environment:

```powershell
python -m venv myenv
.\myenv\Scripts\Activate.ps1
```

Install dependencies:

```powershell
pip install -r requirements.txt
```

Run the server:

```powershell
python main.py
```

Or run with Uvicorn:

```powershell
uvicorn main:app --reload --host 127.0.0.1 --port 8000
```

Open:

```text
http://127.0.0.1:8000/docs
```

## Docker

Build the image:

```powershell
docker build -t starthack-backend .
```

Run the container:

```powershell
docker run --env-file .env -p 8000:8000 starthack-backend
```

Open:

```text
http://127.0.0.1:8000/docs
```

## Railway Deployment

This project includes a `Dockerfile`, so Railway can build and run it automatically.

The container starts with:

```sh
uvicorn main:app --host 0.0.0.0 --port ${PORT:-8000}
```

Railway provides `PORT` automatically.

Steps:

1. Push the project to GitHub.
2. Create a new Railway project.
3. Connect the GitHub repo.
4. Add the required variables in Railway `Variables`.
5. Deploy.

## API Endpoints

### Health Check

```http
GET /health
```

Response:

```json
{
  "status": "ok"
}
```

### Upload Zip

Uploads a zip file to Google Cloud Storage.

```http
POST /upload-zip
```

Form data:

```text
file: file.zip
```

### Status

Returns whether the backend is currently processing a zip and the latest available `.obj`, if one exists.

```http
GET /status
```

Response while ready:

```json
{
  "status": "ready",
  "is_processing": false,
  "latest_obj": {
    "filename": "model.obj",
    "download_url": "/obj-files/model.obj",
    "size_bytes": 12345
  }
}
```

Response while processing:

```json
{
  "status": "busy",
  "is_processing": true,
  "latest_obj": {
    "filename": "previous-model.obj",
    "download_url": "/obj-files/previous-model.obj",
    "size_bytes": 12345
  }
}
```

If no `.obj` has been generated yet, `latest_obj` is `null`.

### Process Zip

Uploads the zip, sends it to the OBJ processor, saves the returned `.obj` temporarily, and returns a download URL.

```http
POST /process-zip
```

Form data:

```text
zip_file: file.zip
```

Example response:

```json
{
  "message": "Obj file processed and saved successfully",
  "filename": "model.obj",
  "path": "/tmp/f/model.obj",
  "download_url": "/obj-files/model.obj",
  "size_bytes": 12345
}
```

Only one process can run at a time. If another process is already running, the endpoint returns:

```http
409 Conflict
```

```json
{
  "detail": "Please wait until the current process finishes and try again"
}
```

### Download Temporary OBJ File

```http
GET /obj-files/{filename}
```

Example:

```text
https://your-service.up.railway.app/obj-files/model.obj
```

The file is stored temporarily. On Railway, temporary files can disappear after a restart, redeploy, or container replacement.

### Download Latest OBJ File

```http
GET /obj-files/latest
```

Returns the latest available `.obj` file. If no model exists yet, it returns `404`.

### Clean Bucket

Deletes objects from the configured Google Cloud Storage bucket.

```http
DELETE /clean-bucket?confirm=true
```

Optional prefix:

```http
DELETE /clean-bucket?confirm=true&prefix=zips/
```

## Logs

The app logs important steps:

- Request start and finish
- Zip validation
- Google Cloud Storage uploads and deletes
- Signed URL generation
- OBJ processor calls
- Temporary `.obj` saves
- Download requests
- Errors and rejected requests

Set log level with:

```env
LOG_LEVEL=INFO
```

For more details:

```env
LOG_LEVEL=DEBUG
```

## Important Notes

- Do not commit `.env`.
- Do not commit `secrets/`.
- Railway should use `GOOGLE_APPLICATION_CREDENTIALS_JSON`, not a local file path.
- `/tmp/f` is temporary storage. Use Google Cloud Storage if generated `.obj` files must be stored permanently.
- The one-at-a-time processing lock works for a single container instance. If the app runs with multiple replicas, use a shared lock such as Redis or a database lock.
