# Define the base image
FROM python:3.11

WORKDIR /inkdeep-backend

COPY requirements.txt /inkdeep-backend/requirements.txt

RUN pip install -r /inkdeep-backend/requirements.txt

EXPOSE 80

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "80"]