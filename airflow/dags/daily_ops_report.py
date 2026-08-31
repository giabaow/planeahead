from datetime import datetime, timedelta
import uuid
from airflow import DAG
from airflow.operators.python import PythonOperator
import psycopg2

DB_CONN = "dbname=aeroops user=aeroops password=aeroops host=postgres port=5432"


def extract_and_aggregate(**context):
    """Doc hazard_reports trong 24h qua, gom nhom theo agent + hazard_type."""
    conn = psycopg2.connect(DB_CONN)
    cur = conn.cursor()
    cur.execute("""
        SELECT source_agent, hazard_type, COUNT(*)
        FROM hazardreport
        WHERE created_at >= NOW() - INTERVAL '24 hours'
        GROUP BY source_agent, hazard_type
    """)
    rows = cur.fetchall()
    cur.close()
    conn.close()
    context["ti"].xcom_push(key="aggregated_rows", value=rows)
    return len(rows)


def write_summary(**context):
    rows = context["ti"].xcom_pull(key="aggregated_rows", task_ids="extract_and_aggregate")
    conn = psycopg2.connect(DB_CONN)
    cur = conn.cursor()
    for source_agent, hazard_type, count in rows:
        cur.execute(
            """INSERT INTO dailyopssummary (id, report_date, source_agent, hazard_type, count, created_at)
               VALUES (%s, CURRENT_DATE, %s, %s, %s, NOW())""",
            (str(uuid.uuid4()), source_agent, hazard_type, count),
        )
    conn.commit()
    cur.close()
    conn.close()


def check_anomaly(**context):
    """So sanh tong so hazard hom nay vs trung binh 7 ngay truoc —
    canh bao neu tang bat thuong (>2x)."""
    conn = psycopg2.connect(DB_CONN)
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM hazardreport WHERE created_at >= NOW() - INTERVAL '24 hours'")
    today_count = cur.fetchone()[0]
    cur.execute("""
        SELECT COUNT(*) FROM hazardreport
        WHERE created_at >= NOW() - INTERVAL '8 days'
          AND created_at < NOW() - INTERVAL '1 day'
    """)
    week_count = cur.fetchone()[0]
    avg = week_count / 7 if week_count else 0
    cur.close()
    conn.close()

    if avg > 0 and today_count > avg * 2:
        print(f"ANOMALY: today={today_count}, 7-day avg={avg:.1f}")
    else:
        print(f"Normal: today={today_count}, 7-day avg={avg:.1f}")


with DAG(
    dag_id="daily_ops_report",
    schedule="0 2 * * *",
    start_date=datetime(2026, 1, 1),
    catchup=False,
    default_args={"retries": 2, "retry_delay": timedelta(minutes=5)},
) as dag:
    t1 = PythonOperator(task_id="extract_and_aggregate", python_callable=extract_and_aggregate)
    t2 = PythonOperator(task_id="write_summary", python_callable=write_summary)
    t3 = PythonOperator(task_id="check_anomaly", python_callable=check_anomaly)

    t1 >> t2 >> t3