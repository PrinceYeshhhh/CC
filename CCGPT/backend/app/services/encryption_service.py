"""
Data Encryption at Rest Service
Enterprise-grade encryption for sensitive data storage
"""

import asyncio
import logging
from typing import Dict, Any, Optional, Union, List
from dataclasses import dataclass
from enum import Enum
import json
import base64
import hashlib
import secrets
from datetime import datetime, timedelta
import structlog

from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa, padding
from cryptography.hazmat.backends import default_backend

from app.core.config import settings
from app.services.redis_cluster import get_redis_cluster

logger = structlog.get_logger()


class EncryptionAlgorithm(Enum):
    """Encryption algorithms"""
    AES_256_GCM = "aes_256_gcm"
    AES_256_CBC = "aes_256_cbc"
    FERNET = "fernet"
    RSA_OAEP = "rsa_oaep"


class KeyType(Enum):
    """Key types"""
    MASTER = "master"
    DATA = "data"
    FIELD = "field"
    FILE = "file"


@dataclass
class EncryptionKey:
    """Encryption key definition"""
    key_id: str
    key_type: KeyType
    algorithm: EncryptionAlgorithm
    key_data: bytes
    created_at: datetime
    expires_at: Optional[datetime] = None
    is_active: bool = True
    version: int = 1
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            'key_id': self.key_id,
            'key_type': self.key_type.value,
            'algorithm': self.algorithm.value,
            'key_data': base64.b64encode(self.key_data).decode(),
            'created_at': self.created_at.isoformat(),
            'expires_at': self.expires_at.isoformat() if self.expires_at else None,
            'is_active': self.is_active,
            'version': self.version
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'EncryptionKey':
        return cls(
            key_id=data['key_id'],
            key_type=KeyType(data['key_type']),
            algorithm=EncryptionAlgorithm(data['algorithm']),
            key_data=base64.b64decode(data['key_data']),
            created_at=datetime.fromisoformat(data['created_at']),
            expires_at=datetime.fromisoformat(data['expires_at']) if data['expires_at'] else None,
            is_active=data['is_active'],
            version=data['version']
        )


class EncryptionService:
    """Enterprise-grade encryption service"""
    
    def __init__(self):
        self.redis_cluster = None
        self.keys: Dict[str, EncryptionKey] = {}
        self.master_key: Optional[EncryptionKey] = None
        self.key_rotation_interval = 30  # days
        self.key_storage_prefix = "encryption:keys"
        
        # Initialize encryption
        self._initialize_encryption()
    
    def _initialize_encryption(self):
        """Initialize encryption service"""
        try:
            # Generate or load master key
            self._load_or_generate_master_key()
            
            # Load existing keys
            asyncio.create_task(self._load_keys())
            
            logger.info("Encryption service initialized")
            
        except Exception as e:
            logger.error(f"Failed to initialize encryption service: {str(e)}")
            raise
    
    def _load_or_generate_master_key(self):
        """Load or generate master encryption key"""
        master_key_id = "master_key"
        
        # Try to load from environment
        master_key_data = getattr(settings, 'MASTER_ENCRYPTION_KEY', None)
        
        if master_key_data:
            # Decode base64 key
            key_data = base64.b64decode(master_key_data)
        else:
            # Generate new master key
            key_data = Fernet.generate_key()
            logger.warning("Generated new master key - store MASTER_ENCRYPTION_KEY in environment")
        
        self.master_key = EncryptionKey(
            key_id=master_key_id,
            key_type=KeyType.MASTER,
            algorithm=EncryptionAlgorithm.FERNET,
            key_data=key_data,
            created_at=datetime.utcnow(),
            is_active=True
        )
    
    async def _load_keys(self):
        """Load encryption keys from storage"""
        try:
            self.redis_cluster = await get_redis_cluster()
            
            # Load all keys
            keys_data = await self.redis_cluster.hgetall(self.key_storage_prefix)
            
            for key_id, key_json in keys_data.items():
                try:
                    key_data = json.loads(key_json)
                    key = EncryptionKey.from_dict(key_data)
                    self.keys[key_id] = key
                except Exception as e:
                    logger.error(f"Failed to load key {key_id}: {str(e)}")
            
            logger.info(f"Loaded {len(self.keys)} encryption keys")
            
        except Exception as e:
            logger.error(f"Failed to load encryption keys: {str(e)}")
    
    async def _store_key(self, key: EncryptionKey):
        """Store encryption key"""
        if not self.redis_cluster:
            return
        
        try:
            key_json = json.dumps(key.to_dict())
            await self.redis_cluster.hset(
                self.key_storage_prefix,
                key.key_id,
                key_json
            )
            
        except Exception as e:
            logger.error(f"Failed to store key {key.key_id}: {str(e)}")
    
    async def generate_key(
        self,
        key_type: KeyType,
        algorithm: EncryptionAlgorithm = EncryptionAlgorithm.AES_256_GCM,
        expires_in_days: int = 365
    ) -> EncryptionKey:
        """Generate new encryption key"""
        key_id = f"{key_type.value}_{secrets.token_hex(16)}"
        
        # Generate key based on algorithm
        if algorithm == EncryptionAlgorithm.FERNET:
            key_data = Fernet.generate_key()
        elif algorithm in [EncryptionAlgorithm.AES_256_GCM, EncryptionAlgorithm.AES_256_CBC]:
            key_data = secrets.token_bytes(32)  # 256 bits
        elif algorithm == EncryptionAlgorithm.RSA_OAEP:
            # Generate RSA key pair
            private_key = rsa.generate_private_key(
                public_exponent=65537,
                key_size=2048,
                backend=default_backend()
            )
            key_data = private_key.private_bytes(
                encoding=serialization.Encoding.PEM,
                format=serialization.PrivateFormat.PKCS8,
                encryption_algorithm=serialization.NoEncryption()
            )
        else:
            raise ValueError(f"Unsupported algorithm: {algorithm}")
        
        # Create key object
        key = EncryptionKey(
            key_id=key_id,
            key_type=key_type,
            algorithm=algorithm,
            key_data=key_data,
            created_at=datetime.utcnow(),
            expires_at=datetime.utcnow() + timedelta(days=expires_in_days),
            is_active=True
        )
        
        # Store key
        self.keys[key_id] = key
        await self._store_key(key)
        
        logger.info(f"Generated new {key_type.value} key: {key_id}")
        return key
    
    def get_key(self, key_id: str) -> Optional[EncryptionKey]:
        """Get encryption key by ID"""
        return self.keys.get(key_id)
    
    def get_active_key(self, key_type: KeyType) -> Optional[EncryptionKey]:
        """Get active key for key type"""
        active_keys = [
            key for key in self.keys.values()
            if key.key_type == key_type and key.is_active and
            (key.expires_at is None or key.expires_at > datetime.utcnow())
        ]
        
        if not active_keys:
            return None
        
        # Return most recent key
        return max(active_keys, key=lambda k: k.created_at)
    
    async def encrypt_data(
        self,
        data: Union[str, bytes],
        key_type: KeyType = KeyType.DATA,
        key_id: str = None
    ) -> Dict[str, Any]:
        """Encrypt data"""
        try:
            # Get encryption key
            if key_id:
                key = self.get_key(key_id)
            else:
                key = self.get_active_key(key_type)
            
            if not key:
                raise ValueError(f"No active key found for type {key_type}")
            
            # Convert data to bytes
            if isinstance(data, str):
                data_bytes = data.encode('utf-8')
            else:
                data_bytes = data
            
            # Encrypt based on algorithm
            if key.algorithm == EncryptionAlgorithm.FERNET:
                fernet = Fernet(key.key_data)
                encrypted_data = fernet.encrypt(data_bytes)
                return {
                    'encrypted_data': base64.b64encode(encrypted_data).decode(),
                    'key_id': key.key_id,
                    'algorithm': key.algorithm.value,
                    'version': key.version
                }
            
            elif key.algorithm == EncryptionAlgorithm.AES_256_GCM:
                # Generate random IV
                iv = secrets.token_bytes(12)  # 96 bits for GCM
                
                # Create cipher
                cipher = Cipher(
                    algorithms.AES(key.key_data),
                    modes.GCM(iv),
                    backend=default_backend()
                )
                encryptor = cipher.encryptor()
                
                # Encrypt data
                encrypted_data = encryptor.update(data_bytes) + encryptor.finalize()
                
                return {
                    'encrypted_data': base64.b64encode(encrypted_data).decode(),
                    'iv': base64.b64encode(iv).decode(),
                    'tag': base64.b64encode(encryptor.tag).decode(),
                    'key_id': key.key_id,
                    'algorithm': key.algorithm.value,
                    'version': key.version
                }
            
            elif key.algorithm == EncryptionAlgorithm.AES_256_CBC:
                # Generate random IV
                iv = secrets.token_bytes(16)  # 128 bits for CBC
                
                # Create cipher
                cipher = Cipher(
                    algorithms.AES(key.key_data),
                    modes.CBC(iv),
                    backend=default_backend()
                )
                encryptor = cipher.encryptor()
                
                # Pad data to block size
                block_size = 16
                padding_length = block_size - (len(data_bytes) % block_size)
                padded_data = data_bytes + bytes([padding_length] * padding_length)
                
                # Encrypt data
                encrypted_data = encryptor.update(padded_data) + encryptor.finalize()
                
                return {
                    'encrypted_data': base64.b64encode(encrypted_data).decode(),
                    'iv': base64.b64encode(iv).decode(),
                    'key_id': key.key_id,
                    'algorithm': key.algorithm.value,
                    'version': key.version
                }
            
            else:
                raise ValueError(f"Unsupported encryption algorithm: {key.algorithm}")
                
        except Exception as e:
            logger.error(f"Encryption failed: {str(e)}")
            raise
    
    async def decrypt_data(self, encrypted_data: Dict[str, Any]) -> bytes:
        """Decrypt data"""
        try:
            key_id = encrypted_data['key_id']
            algorithm = EncryptionAlgorithm(encrypted_data['algorithm'])
            
            # Get decryption key
            key = self.get_key(key_id)
            if not key:
                raise ValueError(f"Key not found: {key_id}")
            
            # Decode encrypted data
            data_bytes = base64.b64decode(encrypted_data['encrypted_data'])
            
            # Decrypt based on algorithm
            if algorithm == EncryptionAlgorithm.FERNET:
                fernet = Fernet(key.key_data)
                decrypted_data = fernet.decrypt(data_bytes)
                return decrypted_data
            
            elif algorithm == EncryptionAlgorithm.AES_256_GCM:
                iv = base64.b64decode(encrypted_data['iv'])
                tag = base64.b64decode(encrypted_data['tag'])
                
                # Create cipher
                cipher = Cipher(
                    algorithms.AES(key.key_data),
                    modes.GCM(iv, tag),
                    backend=default_backend()
                )
                decryptor = cipher.decryptor()
                
                # Decrypt data
                decrypted_data = decryptor.update(data_bytes) + decryptor.finalize()
                return decrypted_data
            
            elif algorithm == EncryptionAlgorithm.AES_256_CBC:
                iv = base64.b64decode(encrypted_data['iv'])
                
                # Create cipher
                cipher = Cipher(
                    algorithms.AES(key.key_data),
                    modes.CBC(iv),
                    backend=default_backend()
                )
                decryptor = cipher.decryptor()
                
                # Decrypt data
                padded_data = decryptor.update(data_bytes) + decryptor.finalize()
                
                # Remove padding
                padding_length = padded_data[-1]
                decrypted_data = padded_data[:-padding_length]
                return decrypted_data
            
            else:
                raise ValueError(f"Unsupported decryption algorithm: {algorithm}")
                
        except Exception as e:
            logger.error(f"Decryption failed: {str(e)}")
            raise
    
    async def encrypt_field(self, field_value: str, field_name: str = None) -> str:
        """Encrypt a database field value"""
        try:
            # Use field-specific key if field_name provided
            key_type = KeyType.FIELD if field_name else KeyType.DATA
            
            encrypted_data = await self.encrypt_data(field_value, key_type)
            
            # Return as JSON string for database storage
            return json.dumps(encrypted_data)
            
        except Exception as e:
            logger.error(f"Field encryption failed: {str(e)}")
            raise
    
    async def decrypt_field(self, encrypted_field: str) -> str:
        """Decrypt a database field value"""
        try:
            # Parse encrypted data
            encrypted_data = json.loads(encrypted_field)
            
            # Decrypt data
            decrypted_bytes = await self.decrypt_data(encrypted_data)
            
            # Return as string
            return decrypted_bytes.decode('utf-8')
            
        except Exception as e:
            logger.error(f"Field decryption failed: {str(e)}")
            raise
    
    async def encrypt_file(self, file_path: str, output_path: str = None) -> str:
        """Encrypt a file"""
        try:
            # Read file
            with open(file_path, 'rb') as f:
                file_data = f.read()
            
            # Encrypt file data
            encrypted_data = await self.encrypt_data(file_data, KeyType.FILE)
            
            # Write encrypted file
            if not output_path:
                output_path = file_path + '.encrypted'
            
            with open(output_path, 'w') as f:
                json.dump(encrypted_data, f)
            
            logger.info(f"File encrypted: {file_path} -> {output_path}")
            return output_path
            
        except Exception as e:
            logger.error(f"File encryption failed: {str(e)}")
            raise
    
    async def decrypt_file(self, encrypted_file_path: str, output_path: str = None) -> str:
        """Decrypt a file"""
        try:
            # Read encrypted file
            with open(encrypted_file_path, 'r') as f:
                encrypted_data = json.load(f)
            
            # Decrypt file data
            decrypted_data = await self.decrypt_data(encrypted_data)
            
            # Write decrypted file
            if not output_path:
                output_path = encrypted_file_path.replace('.encrypted', '')
            
            with open(output_path, 'wb') as f:
                f.write(decrypted_data)
            
            logger.info(f"File decrypted: {encrypted_file_path} -> {output_path}")
            return output_path
            
        except Exception as e:
            logger.error(f"File decryption failed: {str(e)}")
            raise
    
    async def rotate_keys(self):
        """Rotate encryption keys"""
        try:
            current_time = datetime.utcnow()
            
            for key_type in KeyType:
                # Check if key needs rotation
                active_key = self.get_active_key(key_type)
                
                if active_key and active_key.expires_at:
                    days_until_expiry = (active_key.expires_at - current_time).days
                    
                    if days_until_expiry <= 30:  # Rotate 30 days before expiry
                        # Generate new key
                        new_key = await self.generate_key(
                            key_type=key_type,
                            algorithm=active_key.algorithm,
                            expires_in_days=365
                        )
                        
                        # Deactivate old key
                        active_key.is_active = False
                        await self._store_key(active_key)
                        
                        logger.info(f"Rotated key for type {key_type.value}")
            
        except Exception as e:
            logger.error(f"Key rotation failed: {str(e)}")
    
    async def get_encryption_stats(self) -> Dict[str, Any]:
        """Get encryption statistics"""
        try:
            stats = {
                'total_keys': len(self.keys),
                'active_keys': len([k for k in self.keys.values() if k.is_active]),
                'expired_keys': len([k for k in self.keys.values() if k.expires_at and k.expires_at < datetime.utcnow()]),
                'keys_by_type': {},
                'algorithms_used': {},
                'key_rotation_needed': False
            }
            
            # Count keys by type
            for key in self.keys.values():
                key_type = key.key_type.value
                stats['keys_by_type'][key_type] = stats['keys_by_type'].get(key_type, 0) + 1
                
                algorithm = key.algorithm.value
                stats['algorithms_used'][algorithm] = stats['algorithms_used'].get(algorithm, 0) + 1
                
                # Check if rotation needed
                if key.expires_at and (key.expires_at - datetime.utcnow()).days <= 30:
                    stats['key_rotation_needed'] = True
            
            return stats
            
        except Exception as e:
            logger.error(f"Failed to get encryption stats: {str(e)}")
            return {}


# Global encryption service instance (lazy initialization)
encryption_service = None

def get_encryption_service_instance():
    """Get or create encryption service instance"""
    global encryption_service
    if encryption_service is None:
        encryption_service = EncryptionService()
    return encryption_service


async def get_encryption_service() -> EncryptionService:
    """Get encryption service instance"""
    return get_encryption_service_instance()
