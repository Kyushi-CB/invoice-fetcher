#! /usr/bin/python3

from abc import ABC, abstractmethod


class BaseProvider(ABC):
    def __init__(self, output_dir):
        self.output_dir = output_dir

    @abstractmethod
    def login(self):
        pass

    @abstractmethod
    def get_invoice_list(self):
        pass

    @abstractmethod
    def download_invoice(self, invoice_number):
        pass

    @property
    @abstractmethod
    def name(self):
        pass
