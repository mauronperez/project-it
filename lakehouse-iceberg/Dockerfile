FROM apache/spark:3.5.1

USER root

# Versiones: Spark 3.5.1 trae Hadoop 3.3.4 y Scala 2.12.
# hadoop-aws y el SDK de AWS deben ser las versiones que casan con ese Hadoop.
ARG ICEBERG_VERSION=1.5.2
ARG HADOOP_AWS_VERSION=3.3.4
ARG AWS_SDK_VERSION=1.12.262

RUN apt-get update && \
    apt-get install -y --no-install-recommends \
        curl \
        python3-pip \
        python3-dev \
        build-essential \
        vim \
        nano \
        bash-completion && \
    pip3 install --no-cache-dir \
        jupyterlab \
        pyspark==3.5.1 \
        numpy \
        pandas \
        ipython && \
    apt-get clean && \
    rm -rf /var/lib/apt/lists/* && \
    echo ". /usr/share/bash-completion/bash_completion" >> /etc/bash.bashrc

# Jars de Iceberg y S3A dentro de la imagen (la misma para master, worker y jupyter)
RUN curl -fL -o /opt/spark/jars/iceberg-spark-runtime-3.5_2.12-${ICEBERG_VERSION}.jar \
        https://repo1.maven.org/maven2/org/apache/iceberg/iceberg-spark-runtime-3.5_2.12/${ICEBERG_VERSION}/iceberg-spark-runtime-3.5_2.12-${ICEBERG_VERSION}.jar && \
    curl -fL -o /opt/spark/jars/hadoop-aws-${HADOOP_AWS_VERSION}.jar \
        https://repo1.maven.org/maven2/org/apache/hadoop/hadoop-aws/${HADOOP_AWS_VERSION}/hadoop-aws-${HADOOP_AWS_VERSION}.jar && \
    curl -fL -o /opt/spark/jars/aws-java-sdk-bundle-${AWS_SDK_VERSION}.jar \
        https://repo1.maven.org/maven2/com/amazonaws/aws-java-sdk-bundle/${AWS_SDK_VERSION}/aws-java-sdk-bundle-${AWS_SDK_VERSION}.jar && \
    chmod 644 /opt/spark/jars/iceberg-spark-runtime-*.jar \
              /opt/spark/jars/hadoop-aws-*.jar \
              /opt/spark/jars/aws-java-sdk-bundle-*.jar

# Directorios de Jupyter y permisos
RUN mkdir -p \
        /home/spark/jupyter_runtime \
        /home/spark/jupyter_data \
        /home/spark/jupyter_config \
        /opt/spark-notebooks \
        /opt/spark-data && \
    chown -R spark:spark /home/spark /opt/spark-notebooks /opt/spark-data

ENV SHELL=/bin/bash
ENV JUPYTER_RUNTIME_DIR=/home/spark/jupyter_runtime
ENV JUPYTER_DATA_DIR=/home/spark/jupyter_data
ENV JUPYTER_CONFIG_DIR=/home/spark/jupyter_config

USER spark

WORKDIR /opt/spark-notebooks

EXPOSE 8888 4040

# Master y worker sustituyen este comando desde el compose
CMD ["python3", "-m", "jupyterlab", \
     "--ip=0.0.0.0", \
     "--port=8888", \
     "--no-browser"]
