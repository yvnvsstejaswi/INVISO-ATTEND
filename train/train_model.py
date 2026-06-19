import tensorflow as tf
from tensorflow.keras import layers, Model
from tensorflow.keras.optimizers import Adam
import tensorflow_addons as tfa  
from tensorflow.keras.losses import Loss
from tensorflow.keras.models import load_model
from sklearn.preprocessing import LabelEncoder
from tensorflow.keras.applications import InceptionResNetV2
from tensorflow.keras.applications.inception_resnet_v2 import preprocess_input
import numpy as np
import os
import cv2

# Custom FaceNet Architecture
def build_facenet():
    base_model = InceptionResNetV2(
        include_top=False,          
        input_shape=(160, 160, 3),  
        weights='imagenet'         
    )

    base_model.trainable = False

    x = layers.GlobalAveragePooling2D()(base_model.output)
    x = layers.Dense(128)(x)
    outputs = layers.Lambda(lambda z: tf.math.l2_normalize(z, axis=1))(x)  

    return tf.keras.Model(base_model.input, outputs)

class TripletSemiHardLoss(Loss):
    def __init__(self, margin=0.8, **kwargs):
        super().__init__(**kwargs)
        self.margin = margin

    def call(self, y_true, y_pred):
        return tf.reduce_mean(
            tfa.losses.triplet_semihard_loss(  
                y_true=y_true,
                y_pred=y_pred,
                margin=self.margin
            )
        )

    def get_config(self):
        return {"margin": self.margin}

def load_data(dataset_dir):
    images = []
    labels = []
    for user_dir in os.listdir(dataset_dir):
        user_path = os.path.join(dataset_dir, user_dir)
        if not os.path.isdir(user_path):
            continue
            
        user_id = user_dir.split('_')[1]
        
        for img_file in os.listdir(user_path):
            img_path = os.path.join(user_path, img_file)
            
            img = tf.keras.preprocessing.image.load_img(
                img_path, target_size=(160, 160))
            img_array = tf.keras.preprocessing.image.img_to_array(img)
            img_array = preprocess_input(img_array)  

            
            blurred_img = cv2.GaussianBlur(img_array, (3, 3), 0)
            
            brightness_factor = 0.8
            darkened_img = cv2.convertScaleAbs(blurred_img * brightness_factor)

            images.extend([img_array, blurred_img, darkened_img])
            labels.extend([user_id] * 3)  
            
    return np.array(images), np.array(labels)

def create_dataset(dataset_dir, batch_size=32):
    images, labels = load_data(dataset_dir)
    le = LabelEncoder()
    encoded_labels = le.fit_transform(labels)
    dataset = tf.data.Dataset.from_tensor_slices((images, encoded_labels))
    return dataset.shuffle(1024).batch(batch_size).prefetch(tf.data.AUTOTUNE)

def train_facenet(dataset_dir=None, epochs=50, initial_lr=0.00005):
    try:
        if dataset_dir is None:
            dataset_dir = os.path.join("Data", "dataset")
            
        if not os.path.exists(dataset_dir):
            raise FileNotFoundError(f"Dataset directory not found: {dataset_dir}")
                
        dataset = create_dataset(dataset_dir)
        
        model = build_facenet()
        model.build((None, 160, 160, 3))  

        model.summary()

        os.makedirs('static/models', exist_ok=True)

        lr_schedule = tf.keras.optimizers.schedules.PiecewiseConstantDecay(
            boundaries=[1000, 3000],
            values=[initial_lr, initial_lr*0.1, initial_lr*0.01]
        )
        
        model.compile(
            optimizer=Adam(learning_rate=lr_schedule, clipnorm=1.0),
            loss=TripletSemiHardLoss()
        )
        
        callbacks = [
            tf.keras.callbacks.ModelCheckpoint(
                'static/models/facenet_weights.h5',
                save_best_only=True,
                monitor='loss',
                save_weights_only=True
            ),
            tf.keras.callbacks.EarlyStopping(
                patience=5,
                restore_best_weights=True
            )
        ]
        
        history = model.fit(
            dataset,
            epochs=epochs,
            callbacks=callbacks
        )
        
        model.save('static/models/facenet_model.h5')
        return history
    except Exception as e:
        raise RuntimeError(f"Training failed: {str(e)}")

def load_trained_model(model_path='static/models/facenet_weights.h5'):
    custom_objects = {
        'TripletSemiHardLoss': TripletSemiHardLoss,
        'Adam': Adam,
        'triplet_semihard_loss': tfa.losses.triplet_semihard_loss  
    }
    return load_model(model_path, custom_objects=custom_objects)